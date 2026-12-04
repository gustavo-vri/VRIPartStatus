"""Mouser Search API v1 (chave gratuita em mouser.com > My Mouser > APIs)."""
from __future__ import annotations

from .base import Fonte, FonteIndisponivel, info_vazia
from .. import params as P
from .. import status as S

URL = "https://api.mouser.com/api/v1/search"


class Mouser(Fonte):
    nome = "Mouser"
    chave_cfg = "mouser"

    def configurada(self) -> bool:
        return bool(self.cfg.get("api_key"))

    def _post(self, rota: str, corpo: dict) -> dict:
        r = self._req("POST", f"{URL}/{rota}", params={"apiKey": self.cfg["api_key"]}, json=corpo)
        dados = r.json() if r.content else {}
        erros = dados.get("Errors") or []
        if erros:
            msg = "; ".join(str(e.get("Message", e)) for e in erros)
            m = msg.lower()
            if "unique identifier" in m or ("invalid" in m and "key" in m) or "unauthorized" in m:
                self.desativada_motivo = ("API Key recusada pela Mouser — use a chave da SEARCH API "
                                          "(My Mouser > APIs), não a de pedidos/carrinho")
                raise FonteIndisponivel(f"Mouser: {self.desativada_motivo}")
            if "too many" in m or "limit" in m:
                self.desativada_motivo = "limite de consultas da Mouser atingido hoje"
                raise FonteIndisponivel(f"Mouser: {self.desativada_motivo}")
            raise RuntimeError(f"Mouser: {msg}")
        return dados

    def _parte(self, p: dict) -> dict:
        info = info_vazia(self.nome, True)
        info["mpn"] = p.get("ManufacturerPartNumber") or ""
        info["fabricante"] = p.get("Manufacturer") or ""
        bruto = p.get("LifecycleStatus") or ""
        if not bruto and str(p.get("IsDiscontinued", "")).lower() == "true":
            bruto = "Discontinued"
        info["status_bruto"] = bruto or "(em produção)"
        info["status"] = S.normalizar(bruto, True, self.nome)
        info["descricao"] = p.get("Description") or ""
        info["categoria"] = p.get("Category") or ""
        info["datasheet"] = p.get("DataSheetUrl") or ""
        info["url"] = p.get("ProductDetailUrl") or ""
        try:
            info["estoque"] = int(str(p.get("AvailabilityInStock") or "0").replace(".", "").replace(",", ""))
        except ValueError:
            info["estoque"] = None
        attrs = [(a.get("AttributeName", ""), a.get("AttributeValue", "")) for a in p.get("ProductAttributes") or []]
        info["parametros"] = P.mapear(attrs)
        sugerido = (p.get("SuggestedReplacement") or "").strip()
        if sugerido:
            info["substitutos"] = [{"mpn": sugerido, "fabricante": "", "tipo": "Sugerido pelo fabricante (Mouser)",
                                    "fonte": self.nome, "pin_a_pin": None}]
        return self.completar_parametros(info)

    def _consultar(self, pn, fabricante):
        dados = self._post("partnumber", {"SearchByPartRequest": {"mouserPartNumber": pn,
                                                                    "partSearchOptions": "Exact"}})
        partes = [self._parte(p) for p in (dados.get("SearchResults") or {}).get("Parts") or []]
        escolhido = self.escolher(partes, pn, fabricante)
        return escolhido or info_vazia(self.nome, False)

    def _buscar(self, palavras):
        dados = self._post("keyword", {"SearchByKeywordRequest": {
            "keyword": palavras, "records": 50, "startingRecord": 0, "searchOptions": "InStock"}})
        return [self._parte(p) for p in (dados.get("SearchResults") or {}).get("Parts") or []]
