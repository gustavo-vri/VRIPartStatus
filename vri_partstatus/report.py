"""Geração do relatório Excel com as cores de status."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import alternatives as A
from . import status as S
from .parser import normalize_pn

AZUL_VRI = "1F3864"
_fino = Side(style="thin", color="BFBFBF")
BORDA = Border(left=_fino, right=_fino, top=_fino, bottom=_fino)
CAB_FILL = PatternFill("solid", fgColor=AZUL_VRI)
CAB_FONT = Font(bold=True, color="FFFFFF")
COR_CLASSE = {A.DROP_IN: "E2EFDA", A.CONFIRMAR: "FFF2CC", A.REPROJETO: "FCE4D6"}


def _fill(hexcor: str) -> PatternFill:
    return PatternFill("solid", fgColor=hexcor)


def _cabecalho(ws, colunas: list[tuple[str, int]], linha: int = 1):
    for j, (nome, largura) in enumerate(colunas, 1):
        c = ws.cell(row=linha, column=j, value=nome)
        c.fill, c.font, c.border = CAB_FILL, CAB_FONT, BORDA
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(j)].width = largura
    ws.row_dimensions[linha].height = 32
    ws.freeze_panes = ws.cell(row=linha + 1, column=1)


def _status_cell(c, st: str):
    bg, fg = S.CORES.get(st, ("FFFFFF", "000000"))
    c.fill = _fill(bg)
    c.font = Font(bold=True, color=fg)
    c.alignment = Alignment(horizontal="center", vertical="center")


def _status_fonte(info: dict | None) -> str:
    if not info:
        return ""
    if info.get("erro"):
        return "erro"
    st = info.get("status", "")
    if st == S.PENDENTE:
        return "pendente"
    if st == S.NAO_ENCONTRADO:
        return "não encontrado"
    return info.get("status_bruto") or S.ROTULO.get(st, st)


def gerar_relatorio(arquivo: Path, componentes, consolidados, alternativos, status_por_pn, indice,
                    origem: str, fontes: list[str], demo: bool, pendentes: int,
                    avisos_fontes: dict | None = None) -> dict:
    wb = Workbook()
    ws_res = wb.active
    ws_res.title = "Resumo"
    ws = wb.create_sheet("Partnumbers")
    ws_cod = wb.create_sheet("Códigos")
    ws_rev = wb.create_sheet("Revisar manualmente")

    nomes_fontes = [n for n in ["TI (fabricante)", "Mouser", "DigiKey", "Octopart", "Demonstração"] if n in fontes]
    colunas = [("Código", 18), ("Descrição", 40), ("Grupo", 8), ("Categoria", 16), ("Partnumber", 24),
               ("Fabricante", 18), ("STATUS", 14), ("Status detalhado", 30)]
    colunas += [(f"{n}", 16) for n in nomes_fontes]
    colunas += [("Fontes divergem?", 10), ("PN ativo já existente no mesmo código", 28),
                ("Alternativo sugerido", 24), ("Fabricante do alternativo", 18), ("Classificação do alternativo", 30),
                ("Critérios verificados", 44), ("Alternativo já cadastrado em (códigos VRI)", 22),
                ("Outros alternativos", 34), ("Datasheet", 14), ("Linha original (Texto Engenharia)", 40)]
    _cabecalho(ws, colunas)
    idx = {nome: j for j, (nome, _) in enumerate(colunas, 1)}

    cont_pn = Counter()
    linha = 2
    eletronicos = [c for c in componentes if c.familia != "OUTRO"]
    rev = []
    resumo_cod = []
    for comp in eletronicos:
        if not comp.pns:
            rev.append((comp.codigo, comp.descricao, comp.categoria, "", "Nenhum partnumber identificado no Texto Engenharia",
                        comp.texto_engenharia.replace("\r", "")[:300]))
            resumo_cod.append((comp, Counter(), 0))
            continue
        cc = Counter()
        ativos_codigo = [p.pn for p in comp.pns if status_por_pn.get(normalize_pn(p.pn)) == S.ATIVO]
        for p in comp.pns:
            k = normalize_pn(p.pn)
            cons = consolidados.get(k, {"status": S.PENDENTE, "por_fonte": {}})
            st = cons["status"]
            cc[st] += 1
            cont_pn[st] += 1
            alts = alternativos.get(k, [])
            outros_ativos = [x for x in ativos_codigo if normalize_pn(x) != k]
            valores = {
                "Código": comp.codigo, "Descrição": comp.descricao, "Grupo": comp.grupo_estoque,
                "Categoria": comp.categoria, "Partnumber": p.pn,
                "Fabricante": cons.get("fabricante") or p.fabricante or p.fabricante_texto,
                "STATUS": {S.ATIVO: "ATIVO", S.NRND: "NRND", S.EOL: "EOL", S.OBSOLETO: "OBSOLETO",
                           S.DESCONHECIDO: "INDEFINIDO", S.NAO_ENCONTRADO: "NÃO ENCONTRADO",
                           S.PENDENTE: "PENDENTE"}[st],
                "Status detalhado": S.ROTULO.get(st, st),
                "Fontes divergem?": "SIM" if cons.get("divergencia") else "",
                "PN ativo já existente no mesmo código": ", ".join(outros_ativos) if st != S.ATIVO else "",
                "Datasheet": cons.get("datasheet") or "",
                "Linha original (Texto Engenharia)": p.linha_original,
            }
            for n in nomes_fontes:
                valores[n] = _status_fonte(cons.get("por_fonte", {}).get(n))
            if alts:
                a = alts[0]
                valores.update({
                    "Alternativo sugerido": a["mpn"], "Fabricante do alternativo": a["fabricante"],
                    "Classificação do alternativo": A.ROTULO_CLASSE.get(a["classe"], a["classe"]),
                    "Critérios verificados": f'{a["criterios"]}  [{a["origem"]}]',
                    "Alternativo já cadastrado em (códigos VRI)": ", ".join(a["ja_cadastrado"]),
                    "Outros alternativos": "; ".join(f'{b["mpn"]} ({b["fabricante"]}, {b["classe"]})' for b in alts[1:]),
                })
            elif st in (S.NRND, S.EOL, S.OBSOLETO):
                valores["Alternativo sugerido"] = ("— (usar PN ativo do mesmo código)" if outros_ativos
                                                   else "Nenhum alternativo encontrado que atenda à regra")
            for nome, j in idx.items():
                c = ws.cell(row=linha, column=j, value=valores.get(nome, ""))
                c.border = BORDA
                c.alignment = Alignment(vertical="center", wrap_text=nome in ("Descrição", "Critérios verificados",
                                                                              "Outros alternativos"))
            _status_cell(ws.cell(row=linha, column=idx["STATUS"]), st)
            if alts:
                ws.cell(row=linha, column=idx["Classificação do alternativo"]).fill = _fill(COR_CLASSE[alts[0]["classe"]])
            if cons.get("datasheet"):
                c = ws.cell(row=linha, column=idx["Datasheet"], value="abrir")
                c.hyperlink = cons["datasheet"]
                c.font = Font(color="0563C1", underline="single")
            if st == S.NAO_ENCONTRADO:
                rev.append((comp.codigo, comp.descricao, comp.categoria, p.pn,
                            "PN não encontrado em nenhuma fonte (conferir digitação/sufixo)", p.linha_original))
            linha += 1
        resumo_cod.append((comp, cc, len(ativos_codigo)))
    ws.auto_filter.ref = f"A1:{get_column_letter(len(colunas))}{max(linha - 1, 1)}"

    # ---- aba Códigos ------------------------------------------------------
    col_cod = [("Código", 18), ("Descrição", 44), ("Categoria", 18), ("Qtd PNs", 9), ("Ativos", 9),
               ("NRND / EOL / Indef.", 12), ("Obsoletos", 11), ("Não encontrados / pendentes", 14),
               ("Situação do código", 34)]
    _cabecalho(ws_cod, col_cod)
    cont_cod = Counter()
    for i, (comp, cc, n_ativos) in enumerate(resumo_cod, 2):
        total = sum(cc.values())
        laranja = cc[S.NRND] + cc[S.EOL] + cc[S.DESCONHECIDO]
        cinza = cc[S.NAO_ENCONTRADO] + cc[S.PENDENTE]
        if total == 0:
            sit, cor = "Sem PN identificado — revisar", S.NAO_ENCONTRADO
        elif n_ativos == total:
            sit, cor = "OK — todos os PNs ativos", S.ATIVO
        elif n_ativos > 0:
            sit, cor = "Atenção — possui PN não ativo (há PN ativo)", S.NRND
        elif cc[S.OBSOLETO] or cc[S.EOL]:
            sit, cor = "CRÍTICO — nenhum PN ativo", S.OBSOLETO
        elif laranja:
            sit, cor = "Atenção — nenhum PN confirmado como ativo", S.NRND
        else:
            sit, cor = "Revisar — PNs não encontrados/pendentes", S.NAO_ENCONTRADO
        cont_cod[sit.split(" —")[0]] += 1
        vals = [comp.codigo, comp.descricao, comp.categoria, total, n_ativos, laranja, cc[S.OBSOLETO], cinza, sit]
        for j, v in enumerate(vals, 1):
            c = ws_cod.cell(row=i, column=j, value=v)
            c.border = BORDA
        _status_cell(ws_cod.cell(row=i, column=len(vals)), cor)
        ws_cod.cell(row=i, column=len(vals)).alignment = Alignment(horizontal="left")
    ws_cod.auto_filter.ref = f"A1:{get_column_letter(len(col_cod))}{len(resumo_cod) + 1}"

    # ---- aba Revisar ------------------------------------------------------
    _cabecalho(ws_rev, [("Código", 18), ("Descrição", 44), ("Categoria", 18), ("Partnumber", 22),
                        ("Motivo", 46), ("Texto / linha original", 70)])
    for i, r in enumerate(rev, 2):
        for j, v in enumerate(r, 1):
            c = ws_rev.cell(row=i, column=j, value=v)
            c.border = BORDA
            c.alignment = Alignment(vertical="top", wrap_text=j == 6)
    ws_rev.auto_filter.ref = f"A1:F{max(len(rev) + 1, 1)}"

    # ---- aba Resumo -------------------------------------------------------
    ws_res.column_dimensions["A"].width = 46
    ws_res.column_dimensions["B"].width = 18
    ws_res.column_dimensions["C"].width = 60
    ws_res["A1"] = "VRI PartStatus — Ciclo de vida dos partnumbers"
    ws_res["A1"].font = Font(bold=True, size=16, color=AZUL_VRI)
    ws_res["A2"] = f"Gerado em {datetime.now():%d/%m/%Y %H:%M}  |  Origem: {origem}  |  Fontes: {', '.join(fontes)}"
    r = 3
    if demo:
        ws_res.cell(row=r, column=1, value="ATENÇÃO: DADOS SIMULADOS (modo demonstração) — não usar para decisão.")
        ws_res.cell(row=r, column=1).font = Font(bold=True, color="C00000", size=12)
        r += 1
    for nome, motivo in (avisos_fontes or {}).items():
        ws_res.cell(row=r, column=1, value=f"FONTE {nome.upper()} COM PROBLEMA: {motivo}")
        ws_res.cell(row=r, column=1).font = Font(bold=True, color="C00000")
        r += 1
    if pendentes:
        motivo = ("fonte com problema (ver acima)" if avisos_fontes else "cota diária das APIs")
        ws_res.cell(row=r, column=1, value=f"{pendentes} PNs ficaram PENDENTES por {motivo}. "
                                          "Execute de novo para completar (o cache é aproveitado).")
        ws_res.cell(row=r, column=1).font = Font(bold=True, color="C55A11")
        r += 1
    r += 1
    ws_res.cell(row=r, column=1, value="Partnumbers por status").font = Font(bold=True, size=12)
    r += 1
    for st, nome in [(S.ATIVO, "Ativo"), (S.NRND, "NRND — não recomendado p/ novos projetos"),
                     (S.EOL, "EOL / Last Time Buy"), (S.OBSOLETO, "Obsoleto"),
                     (S.DESCONHECIDO, "Indefinido (fontes sem status)"), (S.NAO_ENCONTRADO, "Não encontrado"),
                     (S.PENDENTE, "Pendente")]:
        ws_res.cell(row=r, column=1, value=nome)
        c = ws_res.cell(row=r, column=2, value=cont_pn.get(st, 0))
        _status_cell(c, st)
        r += 1
    ws_res.cell(row=r, column=1, value="Total de partnumbers")
    ws_res.cell(row=r, column=2, value=sum(cont_pn.values())).font = Font(bold=True)
    r += 2
    ws_res.cell(row=r, column=1, value="Códigos por situação").font = Font(bold=True, size=12)
    r += 1
    for sit, n in cont_cod.most_common():
        ws_res.cell(row=r, column=1, value=sit)
        ws_res.cell(row=r, column=2, value=n)
        r += 1
    r += 1
    ws_res.cell(row=r, column=1, value="Legenda").font = Font(bold=True, size=12)
    r += 1
    legenda = [
        (S.ATIVO, "Verde", "Partnumber ativo em todas as fontes consultadas."),
        (S.NRND, "Laranja", "NRND, EOL/Last Time Buy ou status indefinido — planejar troca."),
        (S.OBSOLETO, "Vermelho", "Obsoleto — substituir."),
        (S.NAO_ENCONTRADO, "Cinza", "Não encontrado / pendente — conferir o PN na aba 'Revisar manualmente'."),
    ]
    for st, nome, txt in legenda:
        _status_cell(ws_res.cell(row=r, column=2, value=nome), st)
        ws_res.cell(row=r, column=3, value=txt)
        r += 1
    r += 1
    notas = [
        "Status final = o publicado pelo FABRICANTE quando disponível (TI); senão, o mais crítico entre os "
        "distribuidores. Coluna 'Fontes divergem?' indica discordância.",
        "Alternativos — passivos: mesmo valor, tolerância igual ou melhor, mesmo pitch e footprint; "
        "também exige tensão/potência ≥ e dielétrico igual ou superior.",
        "Alternativos — CIs/semicondutores: mesma função e footprint; pinout confirmado só quando a fonte declara "
        "substituto direto. Footprint diferente = 'NECESSITA RE-PROJETO'.",
        "Critério com '?' = dado não informado pela fonte: conferir no datasheet antes de homologar.",
    ]
    for n in notas:
        ws_res.cell(row=r, column=1, value="• " + n).alignment = Alignment(wrap_text=False)
        r += 1

    wb.save(arquivo)
    return {"pns": dict(cont_pn), "codigos": dict(cont_cod), "total_pns": sum(cont_pn.values()),
            "total_codigos": len(resumo_cod)}
