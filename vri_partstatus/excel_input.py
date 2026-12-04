"""Leitura da planilha de entrada (exportação do Protheus ou planilha própria)."""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from .parser import Componente, montar_componente

# nome lógico -> nomes de coluna aceitos (comparação sem acento/maiúsculas)
COLUNAS = {
    "codigo": ["produto", "codigo", "código", "cod", "b1_cod", "item"],
    "descricao": ["descricao", "descrição", "b1_desc", "desc"],
    "texto": ["texto engenharia", "texto de engenharia", "texto eng", "partnumbers", "partnumber", "pn"],
    "grupo_estoque": ["grupo estoque", "grupo de estoque", "b1_grupo", "grupo"],
    "grupo_produto": ["grupo produto", "grupo de produto"],
    "tipo": ["tipo", "b1_tipo"],
    "situacao": ["ativo inativo", "situacao", "situação", "status", "b1_msblql"],
}


def _norm(s) -> str:
    s = "".join(c for c in unicodedata.normalize("NFKD", str(s)) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().lower()


def _ler_linhas(caminho: Path) -> list[list]:
    suf = caminho.suffix.lower()
    if suf == ".xls":
        import xlrd
        wb = xlrd.open_workbook(str(caminho))
        sh = wb.sheet_by_index(0)
        return [sh.row_values(r) for r in range(sh.nrows)]
    if suf in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(str(caminho), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        return [list(r) for r in ws.iter_rows(values_only=True)]
    if suf in (".csv", ".txt"):
        import csv
        with open(caminho, encoding="utf-8-sig", errors="replace") as f:
            amostra = f.read(4096)
            f.seek(0)
            dialeto = csv.Sniffer().sniff(amostra, delimiters=";,\t")
            return [row for row in csv.reader(f, dialeto)]
    raise ValueError(f"Formato não suportado: {suf}")


def _achar_cabecalho(linhas: list[list]) -> tuple[int, dict[str, int]]:
    for i, row in enumerate(linhas[:30]):
        nomes = [_norm(c) for c in row]
        mapa = {}
        for chave, aceitos in COLUNAS.items():
            for j, n in enumerate(nomes):
                if n in aceitos and chave not in mapa:
                    mapa[chave] = j
        if "codigo" in mapa and "texto" in mapa:
            return i, mapa
    raise ValueError(
        "Não encontrei o cabeçalho. A planilha precisa ter ao menos as colunas "
        "'Produto' (ou 'Código') e 'Texto Engenharia'."
    )


def ler_planilha(caminho: str | Path, grupos_estoque: list[str] | None = None,
                 somente_comprados: bool = True, somente_ativos: bool = True) -> list[Componente]:
    caminho = Path(caminho)
    linhas = _ler_linhas(caminho)
    h, m = _achar_cabecalho(linhas)
    grupos = {g.strip().upper() for g in (grupos_estoque or []) if g.strip()}
    out = []
    for row in linhas[h + 1:]:
        def col(k):
            j = m.get(k)
            v = row[j] if j is not None and j < len(row) else ""
            return "" if v is None else str(v).strip()

        codigo = col("codigo")
        if not codigo or codigo.upper() in ("#N/D", "NAN"):
            continue
        if somente_ativos and "situacao" in m:
            s = _norm(col("situacao"))
            if s in ("inativo", "bloqueado", "1", "sim"):
                continue
        if somente_comprados and "tipo" in m and col("tipo") and _norm(col("tipo")) not in ("comprado", "mp", "mc", "me"):
            continue
        if grupos and "grupo_estoque" in m and col("grupo_estoque").upper() not in grupos:
            continue
        out.append(montar_componente(codigo, col("descricao"), col("texto"), col("grupo_estoque"),
                                     col("grupo_produto"), col("tipo")))
    return out
