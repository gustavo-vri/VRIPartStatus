"""Texas Instruments — API oficial de informações de produto (fonte do FABRICANTE).

Acesso gratuito, mas precisa de aprovação da TI:
  1. Conta my.ti.com  ->  https://www.ti.com/developer-api/overview.html
  2. No portal de API, crie um App com o "Product information API"
  3. Após a aprovação, copie Client ID (Consumer Key) e Client Secret

Para PNs da TI, o status vem direto do fabricante (tem prioridade sobre
distribuidores) e o alternativo é buscado entre as versões ATIVAS do mesmo
CI (mesmo GPN) — ex.: CD4028BM (obsoleto) -> CD4028BM96 (ativo, mesmo SOIC-16).
"""
from __future__ import annotations

import time
from urllib.parse import quote

from .base import Fonte, FonteIndisponivel, info_vazia
from .. import status as S

API = "https://transact.ti.com/v1"
TOKEN_URLS = ["https://transact.ti.com/v1/oauth/accesstoken", "https://transact.ti.com/v1/oauth"]


class TexasInstruments(Fonte):
    nome = "TI (fabricante)"
    chave_cfg = "ti"
    fabricantes = {"Texas Instruments"}
    autoridade_fabricante = True
    PN_TESTE = "CD4028BM"

    def __init__(self, cfg, cache):
        super().__init__(cfg, cache)
        self._token = None
        self._expira = 0.0

    def configurada(self) -> bool:
        return bool(self.cfg.get("client_id") and self.cfg.get("client_secret"))

    def _auth(self) -> dict:
        if not self._token or time.time() > self._expira - 60:
            ultimo = None
            for url in TOKEN_URLS:
                r = self.sess.post(url, data={"grant_type": "client_credentials",
                                              "client_id": self.cfg["client_id"],
                                              "client_secret": self.cfg["client_secret"]}, timeout=30)
                ultimo = r
                if r.status_code == 200 and "access_token" in (r.text or ""):
                    j = r.json()
                    self._token = j["access_token"]
                    self._expira = time.time() + int(j.get("expires_in", 3600))
                    break
            else:
                self.desativada_motivo = (f"login recusado pela TI (HTTP {ultimo.status_code}) — confira as chaves "
                                          "e se o app foi aprovado no portal de API da TI")
                raise FonteIndisponivel(f"TI: {self.desativada_motivo}")
        return {"Authorization": f"Bearer {self._token}", "Accept": "application/json"}

    @staticmethod
    def _produto_json(j) -> dict:
        if isinstance(j, dict):
            for k in ("Product", "product", "Products", "products", "Content", "content"):
                v = j.get(k)
                if isinstance(v, dict):
                    return v
                if isinstance(v, list) and v:
                    return v[0]
            return j
        if isinstance(j, list) and j:
            return j[0]
        return {}

    @staticmethod
    def _g(p: dict, *nomes, padrao=""):
        low = {str(k).lower(): v for k, v in p.items()}
        for n in nomes:
            if n.lower() in low and low[n.lower()] not in (None, ""):
                return low[n.lower()]
        return padrao

    def _info(self, p: dict) -> dict:
        info = info_vazia(self.nome, True)
        g = self._g
        info["mpn"] = g(p, "ProductIdentifier", "OrderablePartNumber", "tiPartNumber")
        info["fabricante"] = "Texas Instruments"
        bruto = str(g(p, "LifeCycleStatus", "lifeCycle"))
        if not bruto and g(p, "Obsolete") is True:
            bruto = "OBSOLETE"
        if g(p, "LifetimeBuy") is True and bruto.upper() == "ACTIVE":
            bruto = "LIFEBUY"
        info["status_bruto"] = bruto
        info["status"] = S.normalizar(bruto, True, self.nome)
        gpn = g(p, "GenericProductIdentifier")
        info["gpn"] = gpn
        info["categoria"] = gpn                       # função = mesmo GPN (mesmo CI)
        info["descricao"] = g(p, "Description", "ProductFamilyDescription")
        info["url"] = g(p, "Url", "url")
        info["datasheet"] = g(p, "DatasheetUrl", "DataSheetUrl")
        pkg = g(p, "IndustryPackageType", "PackageType")
        pin = g(p, "Pin", "Pins")
        info["parametros"] = {k: str(v) for k, v in (("encapsulamento", f"{pkg}-{pin}" if pkg and pin else pkg),
                                                       ("pinos", pin)) if v}
        info["pacote_ti"] = g(p, "PackageType")
        return info

    def _consultar(self, pn, fabricante):
        r = self._req("GET", f"{API}/products/{quote(pn, safe='')}", headers=self._auth())
        if r.status_code == 404:
            return info_vazia(self.nome, False)
        if r.status_code >= 400:
            raise RuntimeError(f"TI HTTP {r.status_code}: {r.text[:150]}")
        p = self._produto_json(r.json())
        return self._info(p) if p else info_vazia(self.nome, False)

    def _substitutos(self, pn):
        """Versões ativas do mesmo CI (mesmo GPN). Mesmo pacote e nº de pinos = pin-a-pin."""
        orig = self.consultar(pn, "Texas Instruments")
        gpn = orig.get("gpn")
        if not orig.get("encontrado") or not gpn:
            return []
        r = self._req("GET", f"{API}/products", headers=self._auth(),
                      params={"GenericProductIdentifier": gpn, "LifeCycleStatus": "ACTIVE", "Page": 0, "Size": 100})
        if r.status_code >= 400:
            return []
        j = r.json()
        lista = j.get("Content") or j.get("content") or j.get("Products") or j.get("products") or \
            (j if isinstance(j, list) else [])
        out = []
        pinos_o = orig["parametros"].get("pinos")
        for p in lista:
            info = self._info(p)
            if info["mpn"].upper() == pn.upper():
                continue
            mesmo = (info.get("pacote_ti") == orig.get("pacote_ti") and
                     info["parametros"].get("pinos") == pinos_o)
            out.append({"mpn": info["mpn"], "fabricante": "Texas Instruments", "fonte": self.nome,
                        "tipo": ("Mesmo CI e encapsulamento — indicado pelo fabricante (TI)" if mesmo
                                 else "Mesmo CI, outro encapsulamento (TI)"),
                        "pin_a_pin": True if mesmo else None, "_info": info})
        return out
