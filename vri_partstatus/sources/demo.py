"""Fonte SIMULADA para demonstração/treinamento (não consulta a internet).

Gera status e alternativos fictícios de forma determinística. Os relatórios
gerados com ela são marcados como DADOS SIMULADOS.
"""
from __future__ import annotations

import hashlib

from .base import Fonte, info_vazia
from .. import params as P
from .. import status as S


class Demo(Fonte):
    nome = "Demonstração"
    chave_cfg = "demo"

    def __init__(self, cfg, cache):
        super().__init__(cfg, cache)
        self.cfg = {"ativo": True, "limite_diario": 10 ** 9, "por_minuto": 10 ** 6}
        self.descricoes: dict[str, tuple[str, str]] = {}   # pn -> (descrição VRI, categoria)

    def configurada(self) -> bool:
        return True

    def cota_restante(self) -> int:
        return 10 ** 9

    def _aguardar(self):
        return

    @staticmethod
    def _h(txt: str) -> int:
        return int(hashlib.md5(txt.encode()).hexdigest()[:8], 16)

    def _consultar(self, pn, fabricante):
        h = self._h(pn.upper()) % 100
        if h < 3:
            return info_vazia(self.nome, False)
        st = (S.ATIVO, "Active") if h < 78 else (S.NRND, "Not For New Designs") if h < 86 else \
             (S.EOL, "Last Time Buy") if h < 93 else (S.OBSOLETO, "Obsolete")
        desc, cat = self.descricoes.get(pn.upper(), ("", ""))
        info = info_vazia(self.nome, True)
        info.update(mpn=pn, fabricante=fabricante or "", status=st[0], status_bruto=st[1],
                    descricao=desc, categoria=cat, estoque=self._h(pn) % 50000)
        info["parametros"] = P.parametros_da_descricao(desc, cat)
        if st[0] != S.ATIVO and cat not in ("Resistor", "Capacitor", "Indutor", "Rede resistiva"):
            n = self._h(pn + "x") % 3
            info["substitutos"] = [
                {"mpn": f"{pn}-ALT{i + 1}", "fabricante": fabricante or "", "fonte": self.nome,
                 "tipo": "Substituto simulado", "pin_a_pin": i == 0,
                 "_info": {**info_vazia(self.nome, True), "mpn": f"{pn}-ALT{i + 1}", "status": S.ATIVO,
                           "status_bruto": "Active", "categoria": cat, "descricao": desc,
                           "parametros": dict(info["parametros"],
                                              encapsulamento=("SOIC-8" if i < 2 else "QFN-16")),
                           "estoque": 1000 * (i + 1)}}
                for i in range(n + 1)
            ]
            info["parametros"].setdefault("encapsulamento", "SOIC-8")
        return info

    def _buscar(self, palavras):
        cat = "Capacitor" if "capacitor" in palavras else "Resistor" if "resistor" in palavras else "Indutor"
        out = []
        for i in range(3):
            info = info_vazia(self.nome, True)
            info.update(mpn=f"SIM-{self._h(palavras) % 99999:05d}-{i}", fabricante=["Yageo", "Vishay", "KEMET"][i],
                        status=S.ATIVO, status_bruto="Active", categoria=cat, descricao=palavras,
                        estoque=5000 * (3 - i))
            info["parametros"] = P.parametros_da_descricao(palavras.replace("Ohm", " ohm"), cat)
            out.append(info)
        return out
