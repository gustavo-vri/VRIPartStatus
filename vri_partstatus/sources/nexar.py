"""Nexar / Octopart (GraphQL). Conta em portal.nexar.com > Create app (Supply)."""
from __future__ import annotations

import time

from .base import Fonte, FonteIndisponivel, info_vazia
from .. import params as P
from .. import status as S

TOKEN_URL = "https://identity.nexar.com/connect/token"
API = "https://api.nexar.com/graphql"

_CAMPOS_PARTE = """
  mpn
  manufacturer { name }
  shortDescription
  category { name }
  bestDatasheet { url }
  octopartUrl
  totalAvail
  specs { attribute { shortname name } displayValue }
"""

Q_MPN = """
query ($q: String!, $similar: Boolean!) {
  supSearchMpn(q: $q, limit: 5) {
    results { part {
      %s
      similarParts @include(if: $similar) { %s }
    } }
  }
}""" % (_CAMPOS_PARTE, _CAMPOS_PARTE)

Q_BUSCA = """
query ($q: String!) {
  supSearch(q: $q, limit: 30, inStockOnly: true) { results { part { %s } } }
}""" % _CAMPOS_PARTE


class Nexar(Fonte):
    nome = "Octopart"
    chave_cfg = "nexar"

    def __init__(self, cfg, cache):
        super().__init__(cfg, cache)
        self._token = None
        self._expira = 0.0
        self._similar_ok = True

    def configurada(self) -> bool:
        return bool(self.cfg.get("client_id") and self.cfg.get("client_secret"))

    def _auth(self) -> dict:
        if not self._token or time.time() > self._expira - 60:
            r = self.sess.post(TOKEN_URL, data={"grant_type": "client_credentials",
                                                 "client_id": self.cfg["client_id"],
                                                 "client_secret": self.cfg["client_secret"],
                                                 "scope": "supply.domain"}, timeout=30)
            if r.status_code != 200:
                self.desativada_motivo = f"falha no login (HTTP {r.status_code})"
                raise FonteIndisponivel(f"Octopart: {self.desativada_motivo}")
            j = r.json()
            self._token = j["access_token"]
            self._expira = time.time() + int(j.get("expires_in", 3600))
        return {"Authorization": f"Bearer {self._token}"}

    def _gql(self, query: str, variaveis: dict) -> dict:
        r = self._req("POST", API, json={"query": query, "variables": variaveis}, headers=self._auth())
        j = r.json()
        if j.get("errors"):
            msg = "; ".join(e.get("message", "") for e in j["errors"])
            if "similarParts" in msg or "not authorized" in msg.lower() and variaveis.get("similar"):
                raise PermissionError(msg)
            if not j.get("data"):
                raise RuntimeError(f"Octopart: {msg[:200]}")
        return j.get("data") or {}

    def _parte(self, p: dict) -> dict:
        info = info_vazia(self.nome, True)
        info["mpn"] = p.get("mpn") or ""
        info["fabricante"] = (p.get("manufacturer") or {}).get("name", "")
        info["descricao"] = p.get("shortDescription") or ""
        info["categoria"] = (p.get("category") or {}).get("name", "")
        info["datasheet"] = (p.get("bestDatasheet") or {}).get("url", "")
        info["url"] = p.get("octopartUrl") or ""
        info["estoque"] = p.get("totalAvail")
        specs = p.get("specs") or []
        attrs, bruto = [], ""
        for s in specs:
            a = s.get("attribute") or {}
            if a.get("shortname") == "lifecyclestatus":
                bruto = s.get("displayValue") or ""
            attrs.append((a.get("shortname") or "", s.get("displayValue") or ""))
            attrs.append((a.get("name") or "", s.get("displayValue") or ""))
        info["status_bruto"] = bruto
        info["status"] = S.normalizar(bruto, True, self.nome)
        info["parametros"] = P.mapear(attrs)
        return self.completar_parametros(info)

    def _consultar(self, pn, fabricante):
        try:
            dados = self._gql(Q_MPN, {"q": pn, "similar": self._similar_ok})
        except PermissionError:
            self._similar_ok = False          # plano sem acesso a similarParts
            dados = self._gql(Q_MPN, {"q": pn, "similar": False})
        res = ((dados.get("supSearchMpn") or {}).get("results")) or []
        partes = []
        for r in res:
            p = r.get("part") or {}
            info = self._parte(p)
            info["substitutos"] = [
                {"mpn": s.get("mpn", ""), "fabricante": (s.get("manufacturer") or {}).get("name", ""),
                 "tipo": "Peça similar (Octopart)", "fonte": self.nome, "pin_a_pin": None,
                 "_info": self._parte(s)}
                for s in (p.get("similarParts") or [])
            ]
            partes.append(info)
        return self.escolher(partes, pn, fabricante) or info_vazia(self.nome, False)

    def _buscar(self, palavras):
        dados = self._gql(Q_BUSCA, {"q": palavras})
        return [self._parte(r.get("part") or {}) for r in ((dados.get("supSearch") or {}).get("results") or [])]
