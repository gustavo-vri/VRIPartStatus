"""Leitura dos códigos ativos no TOTVS Protheus via REST.

Tudo é configurável (URL, autenticação, endpoint, parâmetros e nomes dos campos),
porque cada instalação do Protheus expõe os produtos de um jeito:
  * endpoint genérico do framework (/api/framework/v1/genericQuery), ou
  * um serviço REST customizado (ADVPL/TLPP) criado pela TI da VRI.

O Texto Engenharia costuma ser um campo memo (SYP / MSMM). Se o endpoint não
o devolver, a TI precisa incluí-lo no serviço (ver LEIAME).
"""
from __future__ import annotations

import requests

from .parser import Componente, montar_componente


class ErroTotvs(Exception):
    pass


class Totvs:
    def __init__(self, cfg: dict):
        self.c = cfg["totvs"]
        if not self.c.get("url_base"):
            raise ErroTotvs("URL do TOTVS não configurada (Configurações > TOTVS).")
        self.base = self.c["url_base"].rstrip("/")
        self.sess = requests.Session()
        self.sess.verify = bool(self.c.get("verificar_ssl", True))
        self._autenticar()

    def _autenticar(self):
        user, pwd = self.c.get("usuario", ""), self.c.get("password", "")
        if self.c.get("autenticacao", "basic") == "oauth2":
            r = self.sess.post(f"{self.base}/api/oauth2/v1/token",
                               params={"grant_type": "password", "username": user, "password": pwd},
                               timeout=self.c.get("timeout_s", 60))
            if r.status_code != 200:
                raise ErroTotvs(f"Login OAuth2 recusado (HTTP {r.status_code}): {r.text[:200]}")
            self.sess.headers["Authorization"] = f"Bearer {r.json().get('access_token')}"
        else:
            self.sess.auth = (user, pwd)

    def _pagina(self, pagina: int) -> tuple[list[dict], bool]:
        params = dict(self.c.get("parametros") or {})
        params.update({"page": pagina, "pageSize": self.c.get("tamanho_pagina", 500)})
        r = self.sess.get(self.base + self.c["endpoint"], params=params, timeout=self.c.get("timeout_s", 60))
        if r.status_code in (401, 403):
            raise ErroTotvs("Usuário/senha do TOTVS recusados.")
        if r.status_code >= 400:
            raise ErroTotvs(f"TOTVS respondeu HTTP {r.status_code}: {r.text[:300]}")
        j = r.json()
        if isinstance(j, list):
            return j, False
        itens = j.get("items") or j.get("itens") or j.get("data") or j.get("produtos") or []
        return itens, bool(j.get("hasNext") or j.get("hasnext"))

    def testar(self) -> str:
        itens, _ = self._pagina(1)
        if not itens:
            return "Conectado, mas o endpoint não retornou produtos."
        campos = ", ".join(sorted(itens[0].keys()))
        return f"Conectado. {len(itens)} registros na 1ª página. Campos recebidos: {campos}"

    def produtos(self, progresso=None, grupos_estoque=None, somente_comprados=True) -> list[Componente]:
        mapa = {k: (v or "").lower() for k, v in (self.c.get("campos") or {}).items()}
        grupos = {g.strip().upper() for g in (grupos_estoque or []) if g.strip()}
        out, pagina, aviso_texto = [], 1, False
        while True:
            itens, tem_mais = self._pagina(pagina)
            for it in itens:
                low = {str(k).lower(): v for k, v in it.items()}
                get = lambda k: str(low.get(mapa.get(k, ""), "") or "").strip()
                if get("bloqueado") == "1":
                    continue
                if grupos and get("grupo_estoque").upper() not in grupos:
                    continue
                tipo = get("tipo")
                if somente_comprados and tipo and tipo.upper() not in ("MP", "MC", "ME", "COMPRADO"):
                    continue
                texto = get("texto_engenharia")
                if not texto:
                    aviso_texto = True
                out.append(montar_componente(get("codigo"), get("descricao"), texto, get("grupo_estoque"), "", tipo))
            if progresso:
                progresso(f"TOTVS: {len(out)} códigos lidos (página {pagina})")
            if not tem_mais or not itens:
                break
            pagina += 1
        if aviso_texto and progresso:
            progresso("Atenção: alguns produtos vieram sem Texto Engenharia — confira o campo "
                      f"'{self.c['campos'].get('texto_engenharia')}' na configuração.")
        return out
