"""DigiKey Product Information API v4 (OAuth2 client credentials).

Cadastro gratuito em developer.digikey.com: crie uma "Organization" e um
"Production App" com a API "ProductInformation V4" e copie Client ID/Secret.
"""
from __future__ import annotations

import time
from urllib.parse import quote

from .base import Fonte, FonteIndisponivel, info_vazia
from .. import params as P
from .. import status as S

TOKEN_URL = "https://api.digikey.com/v1/oauth2/token"
API = "https://api.digikey.com/products/v4/search"


class DigiKey(Fonte):
    nome = "DigiKey"
    chave_cfg = "digikey"

    def __init__(self, cfg, cache):
        super().__init__(cfg, cache)
        self._token = None
        self._expira = 0.0

    def configurada(self) -> bool:
        return bool(self.cfg.get("client_id") and self.cfg.get("client_secret"))

    def _headers(self) -> dict:
        if not self._token or time.time() > self._expira - 60:
            r = self.sess.post(TOKEN_URL, data={"client_id": self.cfg["client_id"],
                                                 "client_secret": self.cfg["client_secret"],
                                                 "grant_type": "client_credentials"}, timeout=30)
            if r.status_code != 200:
                self.desativada_motivo = f"falha no login OAuth (HTTP {r.status_code})"
                raise FonteIndisponivel(f"DigiKey: {self.desativada_motivo}")
            j = r.json()
            self._token = j["access_token"]
            self._expira = time.time() + int(j.get("expires_in", 600))
        return {"Authorization": f"Bearer {self._token}", "X-DIGIKEY-Client-Id": self.cfg["client_id"],
                "X-DIGIKEY-Locale-Site": self.cfg.get("site", "US"),
                "X-DIGIKEY-Locale-Language": self.cfg.get("idioma", "en"),
                "X-DIGIKEY-Locale-Currency": self.cfg.get("moeda", "USD"),
                "Content-Type": "application/json", "Accept": "application/json"}

    @staticmethod
    def _categoria(cat: dict | None) -> str:
        nome = ""
        while cat:
            nome = cat.get("Name") or nome
            filhos = cat.get("ChildCategories") or []
            cat = filhos[0] if filhos else None
        return nome

    def _produto(self, p: dict) -> dict:
        info = info_vazia(self.nome, True)
        info["mpn"] = p.get("ManufacturerProductNumber") or ""
        info["fabricante"] = (p.get("Manufacturer") or {}).get("Name", "")
        bruto = (p.get("ProductStatus") or {}).get("Status", "")
        info["status_bruto"] = bruto
        info["status"] = S.normalizar(bruto, True, self.nome)
        d = p.get("Description") or {}
        info["descricao"] = d.get("DetailedDescription") or d.get("ProductDescription") or ""
        info["categoria"] = self._categoria(p.get("Category"))
        info["datasheet"] = p.get("DatasheetUrl") or ""
        info["url"] = p.get("ProductUrl") or ""
        info["estoque"] = p.get("QuantityAvailable")
        attrs = [(x.get("ParameterText", ""), x.get("ValueText", "")) for x in p.get("Parameters") or []]
        info["parametros"] = P.mapear(attrs)
        return self.completar_parametros(info)

    def _keyword(self, palavras: str, limite: int = 25) -> dict:
        corpo = {"Keywords": palavras, "Limit": limite, "Offset": 0}
        r = self._req("POST", f"{API}/keyword", json=corpo, headers=self._headers())
        if r.status_code == 404:
            return {}
        if r.status_code >= 400:
            raise RuntimeError(f"DigiKey HTTP {r.status_code}: {r.text[:200]}")
        return r.json()

    def _consultar(self, pn, fabricante):
        j = self._keyword(pn, 10)
        lista = (j.get("ExactMatches") or []) + (j.get("Products") or [])
        prods = [self._produto(p) for p in lista]
        return self.escolher(prods, pn, fabricante) or info_vazia(self.nome, False)

    def _substitutos(self, pn):
        r = self._req("GET", f"{API}/{quote(pn, safe='')}/substitutions", headers=self._headers())
        if r.status_code >= 400:
            return []
        out = []
        for s in r.json().get("ProductSubstitutes") or []:
            tipo = s.get("SubstituteType") or ""
            out.append({"mpn": s.get("ManufacturerProductNumber") or "",
                        "fabricante": (s.get("Manufacturer") or {}).get("Name", ""),
                        "tipo": f"Substituto DigiKey: {tipo}" if tipo else "Substituto DigiKey",
                        "fonte": self.nome,
                        "pin_a_pin": True if tipo.lower() in ("direct", "mfr recommended", "mfrrecommended",
                                                               "parametric equivalent") else None})
        return out

    def _buscar(self, palavras):
        j = self._keyword(palavras, 50)
        return [self._produto(p) for p in (j.get("Products") or [])]
