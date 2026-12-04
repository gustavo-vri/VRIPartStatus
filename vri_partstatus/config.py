"""Configuração do programa.

Configurações comuns ficam em config.json (ao lado do programa).
Segredos (chaves de API, senha do TOTVS) ficam no Gerenciador de Credenciais
do Windows via 'keyring'; se ele não estiver disponível, caem no config.json.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

APP_NAME = "VRI PartStatus"
KEYRING_SERVICE = "VRI-PartStatus"


def base_dir() -> Path:
    if getattr(sys, "frozen", False):          # executável gerado pelo PyInstaller
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def resource(rel: str) -> Path:
    """Arquivo empacotado (logo etc.), funciona no .py e no .exe."""
    root = Path(getattr(sys, "_MEIPASS", base_dir()))
    p = root / rel
    return p if p.exists() else base_dir() / rel


def data_dir() -> Path:
    """Onde ficam config, cache e logs.

    Rodando pelo Python: a própria pasta do projeto.
    Instalado (.exe): %LOCALAPPDATA%\\VRI PartStatus (Arquivos de Programas não é gravável).
    """
    if getattr(sys, "frozen", False):
        import os
        d = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "VRI PartStatus"
        d.mkdir(parents=True, exist_ok=True)
        return d
    return base_dir()


def pasta_relatorios_padrao() -> Path:
    if getattr(sys, "frozen", False):
        return Path.home() / "Documents" / "VRI PartStatus" / "relatorios"
    return base_dir() / "relatorios"


CONFIG_PATH = data_dir() / "config.json"

SECRET_KEYS = {
    ("mouser", "api_key"),
    ("digikey", "client_secret"),
    ("nexar", "client_secret"),
    ("ti", "client_secret"),
    ("totvs", "password"),
}

DEFAULTS = {
    "pasta_saida": str(pasta_relatorios_padrao()),
    "grupos_estoque": "MPR",
    "somente_comprados": True,
    "validade_cache_dias": 25,
    "pular_busca_alternativo_se_codigo_tem_pn_ativo": False,
    "max_alternativos_por_pn": 3,
    "reserva_cota_alternativos": 0.2,     # fração da cota diária guardada p/ alternativos
    "modo_demonstracao": False,
    "origem_automatica": "totvs",          # totvs | excel
    "planilha_automatica": "",
    "mouser": {"ativo": True, "api_key": "", "limite_diario": 1000, "por_minuto": 28},
    "digikey": {"ativo": True, "client_id": "", "client_secret": "", "limite_diario": 1000,
                "por_minuto": 110, "site": "US", "idioma": "en", "moeda": "USD"},
    "nexar": {"ativo": True, "client_id": "", "client_secret": "", "limite_diario": 2000,
              "por_minuto": 60},
    "ti": {"ativo": True, "client_id": "", "client_secret": "", "limite_diario": 5000, "por_minuto": 60},
    "totvs": {
        "url_base": "",                        # ex.: https://protheus.vri.com.br:8181/rest
        "autenticacao": "basic",               # basic | oauth2
        "usuario": "", "password": "",
        "endpoint": "/api/framework/v1/genericQuery",
        "parametros": {
            "tables": "SB1",
            "fields": "B1_COD,B1_DESC,B1_TIPO,B1_GRUPO,B1_MSBLQL",
            "where": "B1_MSBLQL <> '1' AND D_E_L_E_T_ = ' '",
        },
        "tamanho_pagina": 500,
        "campos": {"codigo": "B1_COD", "descricao": "B1_DESC", "tipo": "B1_TIPO",
                   "grupo_estoque": "B1_GRUPO", "bloqueado": "B1_MSBLQL",
                   "texto_engenharia": "TEXTO_ENG"},
        "verificar_ssl": True,
        "timeout_s": 60,
    },
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _keyring():
    try:
        import keyring
        keyring.get_keyring()
        return keyring
    except Exception:
        return None


def load() -> dict:
    data = {}
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    cfg = _merge(DEFAULTS, data)
    kr = _keyring()
    if kr:
        for sec, key in SECRET_KEYS:
            try:
                v = kr.get_password(KEYRING_SERVICE, f"{sec}.{key}")
            except Exception:
                v = None
            if v:
                cfg[sec][key] = v
    return cfg


def save(cfg: dict) -> None:
    data = copy.deepcopy(cfg)
    kr = _keyring()
    if kr:
        for sec, key in SECRET_KEYS:
            val = data.get(sec, {}).get(key, "")
            try:
                if val:
                    kr.set_password(KEYRING_SERVICE, f"{sec}.{key}", val)
                data[sec][key] = ""            # não grava segredo em texto puro
            except Exception:
                pass                            # sem cofre: mantém no arquivo
    CONFIG_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
