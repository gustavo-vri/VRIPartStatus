"""Parâmetros técnicos: nomes canônicos, leitura de valores e encapsulamentos."""
from __future__ import annotations

import re

# nome canônico -> trechos aceitos no nome do atributo das fontes (minúsculo)
SINONIMOS = {
    "resistencia": ["resistance"],
    "capacitancia": ["capacitance"],
    "indutancia": ["inductance"],
    "tolerancia": ["tolerance"],
    "potencia": ["power (watts)", "power rating", "powerrating", "power - max", "power"],
    "tensao": ["voltage - rated", "voltage rating dc", "voltagerating", "voltage rating", "rated voltage"],
    "dieletrico": ["dielectric", "temperature coefficient", "temperaturecoefficient"],
    "encapsulamento": ["package / case", "package/case", "case_package", "case code - in", "case code (in)", "package"],
    "encapsulamento_fornecedor": ["supplier device package"],
    "pitch": ["lead spacing", "leadpitch", "lead pitch", "pitch"],
    "pinos": ["number of pins", "numberofpins", "number of positions", "number of contacts", "pin count", "positions"],
    "montagem": ["mounting type", "mounting style", "mount"],
    "frequencia": ["frequency"],
}
_ORDEM = list(SINONIMOS)


def canonico(nome_atributo: str) -> str | None:
    n = (nome_atributo or "").strip().lower()
    for canon in _ORDEM:
        for s in SINONIMOS[canon]:
            if n == s:
                return canon
    for canon in _ORDEM:
        for s in SINONIMOS[canon]:
            if s in n and not (canon == "potencia" and "supply" in n):
                return canon
    return None


def mapear(atributos: list[tuple[str, str]]) -> dict[str, str]:
    out: dict[str, str] = {}
    for nome, valor in atributos:
        c = canonico(nome)
        if c and valor not in (None, "", "-") and c not in out:
            out[c] = str(valor)
    return out


# ---------------------------------------------------------------------------
_PREF = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3,
         "M": 1e6, "G": 1e9, "R": 1.0, "r": 1.0, "P": 1e-12, "N": 1e-9, "U": 1e-6, "": 1.0}


def numero(s: str | None, grandeza: str = "") -> float | None:
    """'10 kOhms' -> 10000 ; '4.7µF' -> 4.7e-6 ; '4K7' -> 4700 ; '1/4W' -> 0.25 ; '±1%' -> 1."""
    if s is None:
        return None
    t = str(s).strip().replace(",", ".").replace("Ω", "").replace("±", "").replace("+/-", "")
    m = re.search(r"(\d+)\s*/\s*(\d+)\s*W", t, re.I)
    if m and grandeza == "potencia":
        return int(m.group(1)) / int(m.group(2))
    # notação 4K7, 6P8, 0R1
    m = re.match(r"^\s*(\d+)([pnuµμmkKMRGrPNU])(\d+)\s*([a-zA-Z]*)\s*$", t)
    if m:
        return float(f"{m.group(1)}.{m.group(3)}") * _PREF[m.group(2)]
    if grandeza in ("capacitancia", "indutancia"):
        t = re.sub(r"(?<=[\d\s])([PNU])(?=[FH]|\b)", lambda x: x.group(1).lower(), t)
    m = re.search(r"(\d+(?:\.\d+)?)\s*([pnuµμmkKMG]?)", t)
    if not m:
        return None
    v = float(m.group(1))
    pref = m.group(2)
    if pref == "M" and grandeza in ("capacitancia", "indutancia"):
        pref = "m"                                  # alguns textos usam M p/ mili
    return v * _PREF.get(pref, 1.0)


def pitch_mm(s: str | None) -> float | None:
    if not s:
        return None
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*mm", str(s), re.I)
    if m:
        return float(m.group(1).replace(",", "."))
    m = re.search(r"(\d*\.\d+)\s*(\"|in)", str(s))
    if m:
        return round(float(m.group(1)) * 25.4, 2)
    return None


_DIELETRICO_RANK = {"C0G": 4, "NP0": 4, "COG": 4, "NPO": 4, "X8R": 3, "X7R": 3, "X7S": 2, "X6S": 2,
                    "X5R": 2, "X7T": 2, "Y5V": 1, "Z5U": 1}


def dieletrico(s: str | None) -> str | None:
    if not s:
        return None
    m = re.search(r"\b(C0G|COG|NP0|NPO|X8R|X7R|X7S|X6S|X5R|X7T|Y5V|Z5U)\b", str(s).upper())
    if not m:
        return None
    return {"COG": "C0G", "NPO": "C0G", "NP0": "C0G"}.get(m.group(1), m.group(1))


def rank_dieletrico(d: str | None) -> int:
    return _DIELETRICO_RANK.get(d or "", 0)


# ---------------------------------------------------------------------------
# Encapsulamentos
# ---------------------------------------------------------------------------
_CHIP = re.compile(r"(?<!\d)(01005|0201|0402|0603|0805|1008|1206|1210|1806|1812|2010|2220|2512)(?!\d)")
_FAMILIAS = sorted([
    "SOT23", "SOT223", "SOT323", "SOT363", "SOT89", "SOT563", "SOT353", "SOT143", "SOT457", "SOT666",
    "TSOT23", "SC70", "SC59", "SC74", "SC88", "SC89", "TO92", "TO220", "TO247", "TO252", "TO263", "TO126",
    "TO3P", "TO236", "TO261", "TO243", "DPAK", "D2PAK", "IPAK", "SOD123F", "SOD123", "SOD323", "SOD523",
    "SOD80", "SOD882", "MINIMELF", "MICROMELF", "MELF", "SMA", "SMB", "SMC", "DO214AC", "DO214AA", "DO214AB",
    "DO41", "DO35", "DO15", "DO201AD", "DO201", "SOIC", "SOP", "SSOP", "TSSOP", "HTSSOP", "MSOP", "VSSOP",
    "QSOP", "SO", "VQFN", "WQFN", "UQFN", "QFN", "DFN", "TDFN", "UDFN", "WDFN", "LQFP", "TQFP", "QFP",
    "PLCC", "PDIP", "DIP", "SIP", "BGA", "LGA", "WLCSP", "WSON", "VSON", "SON", "TSOP", "HC49", "POWERPAK",
    "LFPAK", "SMD", "RADIAL", "AXIAL",
], key=len, reverse=True)
_ALIAS = {"SO": "SOIC", "TO236": "SOT23", "SC59": "SOT23", "TO261": "SOT223", "TO243": "SOT89",
          "DPAK": "TO252", "D2PAK": "TO263", "SMA": "DO214AC", "SMB": "DO214AA", "SMC": "DO214AB",
          "MINIMELF": "SOD80", "PDIP": "DIP", "TSOT23": "SOT23", "SC74": "SOT457", "SC88": "SOT363",
          "SC70": "SOT323"}


def _familia_pinos(peca: str) -> tuple[str, int | None]:
    p = re.sub(r"[\s\-_/.]", "", peca.upper())
    pinos = None
    m = re.match(r"^(\d{1,3})(?=[A-Z])", p)            # "8SOIC"
    if m:
        pinos = int(m.group(1))
        p = p[m.end():]
    for fam in _FAMILIAS:
        if p.startswith(fam):
            resto = p[len(fam):]
            m2 = re.match(r"^(\d{1,3})", resto)
            if m2 and pinos is None and fam not in ("SOD123F",):
                pinos = int(m2.group(1))
            return _ALIAS.get(fam, fam), pinos
    return p, pinos


def encapsulamento(texto: str | None, pinos_param: str | None = None) -> dict:
    """Resumo do encapsulamento: chip (0603...), famílias, nº de pinos e largura."""
    info = {"chip": None, "familias": set(), "pinos": None, "largura_mm": None, "texto": texto or ""}
    if not texto:
        return info
    t = str(texto)
    m = _CHIP.search(t)
    if m:
        info["chip"] = m.group(1)
    m = re.search(r"(\d+(?:\.\d+)?)\s*mm\s*width", t, re.I)
    if m:
        info["largura_mm"] = float(m.group(1))
    base = re.sub(r"\([^)]*\)", "", t)
    for peca in re.split(r"[,;]", base):
        peca = peca.strip()
        if not peca:
            continue
        fam, pin = _familia_pinos(peca)
        if fam:
            info["familias"].add(fam)
        if pin and not info["pinos"]:
            info["pinos"] = pin
    if pinos_param:
        n = re.search(r"\d+", str(pinos_param))
        if n:
            info["pinos"] = int(n.group(0))
    return info


def mesmo_encapsulamento(a: dict, b: dict) -> bool | None:
    """True/False quando dá para afirmar; None quando falta informação."""
    if a["chip"] or b["chip"]:
        if a["chip"] and b["chip"]:
            return a["chip"] == b["chip"]
        return None
    if not a["familias"] or not b["familias"]:
        return None
    if not (a["familias"] & b["familias"]):
        return False
    if a["pinos"] and b["pinos"] and a["pinos"] != b["pinos"]:
        return False
    if a["largura_mm"] and b["largura_mm"] and abs(a["largura_mm"] - b["largura_mm"]) > 0.3:
        return False
    return True


# ---------------------------------------------------------------------------
# Parâmetros a partir de texto livre (descrição do distribuidor ou da VRI)
# ---------------------------------------------------------------------------
_RX_OHM = re.compile(r"(\d+(?:[.,]\d+)?)\s*([kKmM]?)\s*(?:ohms?|Ω)", re.I)
_RX_RKM_R = re.compile(r"(?<![\w.])(\d+[RKM]\d*R?|\d+(?:[.,]\d+)?[KM]?R?)(?=\s|$)")
_RX_F = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?\s*[pnuµμ]F|\d+[PNUµ]\d+F?)(?![a-z])", re.I)
_RX_H = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?\s*[nuµμm]H|\d+[NUµ]\d+H?)(?![a-z])", re.I)
_RX_TOL = re.compile(r"[±]?\s*(\d+(?:[.,]\d+)?)\s*%")
_RX_V = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*(K?)V(?:DC|CC|AC)?\b", re.I)
_RX_W = re.compile(r"(?<![\w.])(\d+/\d+|\d+(?:[.,]\d+)?)\s*(m?)W\b")
_RX_HZ = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*([kKM]?)HZ\b", re.I)


def parametros_da_descricao(texto: str | None, categoria: str = "") -> dict[str, str]:
    if not texto:
        return {}
    t = str(texto)
    out: dict[str, str] = {}
    cat = (categoria or "").lower()
    m = _CHIP.search(t)
    if m:
        out["encapsulamento"] = m.group(1)
    m = _RX_OHM.search(t)
    if m:
        out["resistencia"] = f"{m.group(1)}{m.group(2)}"
    elif "resist" in cat or re.search(r"\bRES(ISTOR)?\b", t, re.I):
        for tok in _RX_RKM_R.findall(t):
            if tok != out.get("encapsulamento") and not re.fullmatch(r"\d{4}", tok) and re.search(r"[RKM]", tok, re.I):
                out["resistencia"] = tok
                break
    m = _RX_F.search(t)
    if m:
        out["capacitancia"] = m.group(1)
    m = _RX_H.search(t)
    if m:
        out["indutancia"] = m.group(1)
    m = _RX_TOL.search(t)
    if m:
        out["tolerancia"] = m.group(1) + "%"
    m = _RX_V.search(t)
    if m:
        out["tensao"] = str(float(m.group(1).replace(",", ".")) * (1000 if m.group(2) else 1))
    m = _RX_W.search(t)
    if m:
        v = m.group(1)
        out["potencia"] = (v + "W") if not m.group(2) else str(float(v.replace(",", ".")) / 1000) + "W"
    d = dieletrico(t)
    if d:
        out["dieletrico"] = d
    m = _RX_HZ.search(t)
    if m:
        out["frequencia"] = m.group(1) + m.group(2) + "Hz"
    return out
