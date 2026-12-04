"""Regra de sugestão de alternativos.

PASSIVOS (resistor, capacitor, indutor, rede resistiva, cristal):
    mesmo valor, mesma tolerância (ou melhor), mesmo pitch e mesmo footprint.
    Verificações de segurança adicionais: tensão >= original (capacitor),
    potência >= original (resistor), dielétrico igual ou superior (cerâmico).

CIRCUITOS INTEGRADOS / SEMICONDUTORES / ELETROMECÂNICOS:
    mesma função, mesmo footprint e mesmo pinout.
    Sem footprint igual -> sugere mesma função com aviso "NECESSITA RE-PROJETO".
    Pinout só é dado como confirmado quando a fonte declara o substituto como
    direto/pin-a-pin; caso contrário o relatório pede conferência no datasheet.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import params as P
from . import status as S

DROP_IN = "DROP-IN"
CONFIRMAR = "CONFIRMAR"
REPROJETO = "RE-PROJETO"

ROTULO_CLASSE = {
    DROP_IN: "Substituto direto (drop-in)",
    CONFIRMAR: "Compatível — conferir no datasheet",
    REPROJETO: "Mesma função — NECESSITA RE-PROJETO (footprint diferente)",
}
_ORDEM = {DROP_IN: 0, CONFIRMAR: 1, REPROJETO: 2}

GRANDEZA_PRINCIPAL = {
    "Resistor": "resistencia", "Rede resistiva": "resistencia", "Capacitor": "capacitancia",
    "Indutor": "indutancia", "Cristal/Oscilador": "frequencia",
}


@dataclass
class Avaliacao:
    aceito: bool
    classe: str = ""
    criterios: list[str] = field(default_factory=list)
    motivo_rejeicao: str = ""


def _rel_igual(a: float, b: float, tol: float = 0.005) -> bool:
    return abs(a - b) <= tol * max(abs(a), abs(b), 1e-30)


def familia_regra(categoria: str, familia: str) -> str:
    if categoria in GRANDEZA_PRINCIPAL:
        return "PASSIVO"
    return "FUNCAO"


def avaliar(orig: dict, cand: dict, categoria: str, familia: str, pin_a_pin: bool | None = None) -> Avaliacao:
    """orig/cand: dicts com 'parametros', 'categoria', 'status'."""
    if cand.get("status") != S.ATIVO:
        return Avaliacao(False, motivo_rejeicao="candidato não está ativo")
    po, pc = orig.get("parametros", {}), cand.get("parametros", {})
    crit: list[str] = []
    duvida = False

    enc_o = P.encapsulamento(po.get("encapsulamento") or po.get("encapsulamento_fornecedor"), po.get("pinos"))
    enc_c = P.encapsulamento(pc.get("encapsulamento") or pc.get("encapsulamento_fornecedor"), pc.get("pinos"))
    mesmo_fp = P.mesmo_encapsulamento(enc_o, enc_c)

    if familia_regra(categoria, familia) == "PASSIVO":
        g = GRANDEZA_PRINCIPAL[categoria]
        vo, vc = P.numero(po.get(g), g), P.numero(pc.get(g), g)
        if vo is None or vc is None:
            return Avaliacao(False, motivo_rejeicao="valor não confirmado")
        if not _rel_igual(vo, vc):
            return Avaliacao(False, motivo_rejeicao="valor diferente")
        crit.append("valor ✓")

        to, tc = P.numero(po.get("tolerancia"), "tolerancia"), P.numero(pc.get("tolerancia"), "tolerancia")
        if to is not None:
            if tc is None:
                crit.append("tolerância ?"); duvida = True
            elif tc > to + 1e-9:
                return Avaliacao(False, motivo_rejeicao="tolerância pior")
            else:
                crit.append("tolerância ✓" if abs(tc - to) < 1e-9 else "tolerância ✓ (melhor)")

        if mesmo_fp is False:
            return Avaliacao(False, motivo_rejeicao="footprint diferente")
        if mesmo_fp is None:
            crit.append("footprint ?"); duvida = True
        else:
            crit.append("footprint ✓")

        pio, pic = P.pitch_mm(po.get("pitch")), P.pitch_mm(pc.get("pitch"))
        if pio is not None:
            if pic is None:
                crit.append("pitch ?"); duvida = True
            elif abs(pio - pic) > 0.05:
                return Avaliacao(False, motivo_rejeicao="pitch diferente")
            else:
                crit.append("pitch ✓")

        if g == "capacitancia":
            vto, vtc = P.numero(po.get("tensao"), "tensao"), P.numero(pc.get("tensao"), "tensao")
            if vto is not None:
                if vtc is None:
                    crit.append("tensão ?"); duvida = True
                elif vtc + 1e-9 < vto:
                    return Avaliacao(False, motivo_rejeicao="tensão menor")
                else:
                    crit.append("tensão ✓")
            do, dc = P.dieletrico(po.get("dieletrico")), P.dieletrico(pc.get("dieletrico"))
            if do:
                if not dc:
                    crit.append("dielétrico ?"); duvida = True
                elif P.rank_dieletrico(dc) < P.rank_dieletrico(do):
                    return Avaliacao(False, motivo_rejeicao="dielétrico inferior")
                else:
                    crit.append(f"dielétrico ✓ ({dc})")
        if g == "resistencia":
            wo, wc = P.numero(po.get("potencia"), "potencia"), P.numero(pc.get("potencia"), "potencia")
            if wo is not None:
                if wc is None:
                    crit.append("potência ?"); duvida = True
                elif wc + 1e-9 < wo:
                    return Avaliacao(False, motivo_rejeicao="potência menor")
                else:
                    crit.append("potência ✓")
        return Avaliacao(True, CONFIRMAR if duvida else DROP_IN, crit)

    # ---- CIs, semicondutores, eletromecânicos: função + footprint + pinout ----
    # categorias só são comparáveis dentro da mesma fonte (cada distribuidor tem sua taxonomia)
    cats = orig.get("categorias") or {}
    co = (cats.get(cand.get("fonte"), "") or "").strip().lower()
    cc = (cand.get("categoria") or "").strip().lower()
    if co and cc:
        if co != cc and not pin_a_pin:
            return Avaliacao(False, motivo_rejeicao="função/categoria diferente")
        crit.append("função ✓" if co == cc else "função ✓ (declarada pela fonte)")
    else:
        crit.append("função ?")
        duvida = True

    if categoria == "Conector":
        pio, pic = P.pitch_mm(po.get("pitch")), P.pitch_mm(pc.get("pitch"))
        if pio is not None and pic is not None and abs(pio - pic) > 0.05:
            mesmo_fp = False

    if mesmo_fp is False:
        crit.append("footprint ✗")
        return Avaliacao(True, REPROJETO, crit)
    if mesmo_fp is None:
        crit.append("footprint ?")
        duvida = True
    else:
        crit.append("footprint ✓")

    if pin_a_pin:
        crit.append("pinout ✓ (substituto direto)")
    else:
        crit.append("pinout: conferir datasheet")
        duvida = True
    return Avaliacao(True, CONFIRMAR if duvida else DROP_IN, crit)


def palavras_busca(orig: dict, categoria: str) -> str | None:
    """Palavras-chave para buscar equivalentes de passivos nos distribuidores."""
    p = orig.get("parametros", {})
    enc = P.encapsulamento(p.get("encapsulamento") or p.get("encapsulamento_fornecedor"))
    fp = enc["chip"] or (p.get("encapsulamento") or "").split("(")[0].strip()
    tol = (p.get("tolerancia", "") or "").replace("±", "").replace(" ", "")
    if categoria in ("Resistor", "Rede resistiva") and p.get("resistencia"):
        v = P.numero(p["resistencia"], "resistencia")
        if v is None:
            return None
        txt = _fmt(v, "Ohm", {1e6: "M", 1e3: "k", 1: ""})
        return " ".join(x for x in ["resistor", txt, tol, fp] if x)
    if categoria == "Capacitor" and p.get("capacitancia"):
        v = P.numero(p["capacitancia"], "capacitancia")
        if v is None:
            return None
        txt = _fmt(v, "F", {1e-6: "u", 1e-9: "n", 1e-12: "p"})
        tens = P.numero(p.get("tensao"), "tensao")
        return " ".join(x for x in ["capacitor", txt, f"{tens:g}V" if tens else "",
                                    P.dieletrico(p.get("dieletrico")) or "", fp] if x)
    if categoria == "Indutor" and p.get("indutancia"):
        v = P.numero(p["indutancia"], "indutancia")
        if v is None:
            return None
        txt = _fmt(v, "H", {1e-3: "m", 1e-6: "u", 1e-9: "n"})
        return " ".join(x for x in ["inductor", txt, tol, fp] if x)
    return None


def _fmt(v: float, unid: str, escalas: dict) -> str:
    for esc, pref in sorted(escalas.items(), reverse=True):
        if v >= esc * 0.999:
            n = v / esc
            return f"{n:g}{pref}{unid}"
    esc, pref = min(escalas.items())
    return f"{v / esc:g}{pref}{unid}"


def ordenar(sugestoes: list[dict]) -> list[dict]:
    return sorted(sugestoes, key=lambda s: (_ORDEM.get(s["classe"], 9),
                                            0 if s.get("ja_cadastrado") else 1,
                                            -(s.get("estoque") or 0)))
