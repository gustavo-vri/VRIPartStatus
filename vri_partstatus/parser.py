"""Extração de partnumbers do Texto Engenharia e classificação dos componentes.

Formato típico do Texto Engenharia no Protheus:
    linha 1 : descrição
    linha 2+: "<PN> <FABRICANTE>"  ou  "<PN> - <FABRICANTE>"
Linhas de especificação (PCI, visores, observações) são ignoradas.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Fabricantes conhecidos (forma no texto -> nome normalizado)
# ---------------------------------------------------------------------------
MANUFACTURERS = {
    "VISHAY": "Vishay", "DALE": "Vishay", "SPRAGUE": "Vishay", "BEYSCHLAG": "Vishay",
    "YAGEO": "Yageo", "PHYCOMP": "Yageo",
    "TEXAS": "Texas Instruments", "TEXAS INSTRUMENTS": "Texas Instruments", "TI": "Texas Instruments",
    "NATIONAL": "Texas Instruments", "BURR-BROWN": "Texas Instruments",
    "ON": "onsemi", "ONSEMI": "onsemi", "ON SEMI": "onsemi", "ON SEMICONDUCTOR": "onsemi",
    "FAIRCHILD": "onsemi", "MOTOROLA": "onsemi",
    "PANASONIC": "Panasonic", "KEMET": "KEMET", "BOURNS": "Bourns",
    "AVX": "KYOCERA AVX", "KYOCERA": "KYOCERA AVX", "KYOCERA AVX": "KYOCERA AVX",
    "EPCOS": "TDK", "EPCOS/TDK": "TDK", "TDK": "TDK", "TDK-EPC": "TDK",
    "TE": "TE Connectivity", "TE CONNECTIVITY": "TE Connectivity", "AMP": "TE Connectivity",
    "TYCO": "TE Connectivity", "TE/LINX": "TE Connectivity",
    "ROHM": "Rohm", "STACKPOLE": "Stackpole", "MOLEX": "Molex", "NXP": "NXP", "PHILIPS": "NXP",
    "FREESCALE": "NXP", "NEXPERIA": "Nexperia",
    "MURATA": "Murata", "SAMSUNG": "Samsung Electro-Mechanics",
    "ST": "STMicroelectronics", "STM": "STMicroelectronics", "STMICROELECTRONICS": "STMicroelectronics",
    "METALTEX": "Metaltex", "WURTH": "Würth Elektronik", "WÜRTH": "Würth Elektronik",
    "WURTH ELEKTRONIK": "Würth Elektronik",
    "MICROCHIP": "Microchip", "MICROCHIP TECHNOLOGY": "Microchip", "ATMEL": "Microchip",
    "KOA": "KOA Speer", "KOA SPEER": "KOA Speer", "DIODES": "Diodes Inc.", "DIODES INC": "Diodes Inc.",
    "JST": "JST", "KINKONG": "Kinkong", "WAGO": "WAGO", "KINGBRIGHT": "Kingbright",
    "SEMIKRON": "Semikron", "LITTELFUSE": "Littelfuse", "INFINEON": "Infineon",
    "INTERNATIONAL RECTIFIER": "Infineon", "IR": "Infineon", "CYPRESS": "Infineon",
    "NICHICON": "Nichicon", "ROYALOHM": "Royalohm", "EVERLIGHT": "Everlight",
    "WALSIN": "Walsin", "OHMITE": "Ohmite", "PHOENIX": "Phoenix Contact",
    "PHOENIX CONTACT": "Phoenix Contact", "SUPU": "Supu", "KEFA": "Kefa",
    "TOSHIBA": "Toshiba", "HOSONIC": "Hosonic", "COMMTEK": "Commtek", "ABRACON": "Abracon",
    "TAIYO": "Taiyo Yuden", "TAIYO YUDEN": "Taiyo Yuden", "MAXIM": "Analog Devices",
    "ANALOG": "Analog Devices", "ANALOG DEVICES": "Analog Devices", "LINEAR": "Analog Devices",
    "LINEAR TECHNOLOGY": "Analog Devices", "DIOTEC": "Diotec", "AUK": "AUK", "MCC": "MCC",
    "AMPHENOL": "Amphenol", "3M": "3M", "CORNELL": "Cornell Dubilier",
    "CORNELL DUBILIER": "Cornell Dubilier", "WEIDMULLER": "Weidmüller", "ALTERA": "Intel",
    "INTEL": "Intel", "COILCRAFT": "Coilcraft", "RENESAS": "Renesas", "NEC": "Renesas",
    "HITACHI": "Renesas", "SAMTEC": "Samtec", "OMRON": "Omron", "ALPS": "Alps Alpine",
    "MELEXIS": "Melexis", "WINBOND": "Winbond", "FINDER": "Finder", "TIANBO": "Tianbo",
    "MACOM": "MACOM", "FERROCORE": "Ferrocore", "LITEON": "Lite-On", "LITE-ON": "Lite-On",
    "OSRAM": "ams OSRAM", "BROADCOM": "Broadcom", "AVAGO": "Broadcom", "HARWIN": "Harwin",
    "HIROSE": "Hirose", "ECS": "ECS", "EPSON": "Epson", "SILICON LABS": "Silicon Labs",
    "SILABS": "Silicon Labs", "FTDI": "FTDI", "ESPRESSIF": "Espressif", "MEAN WELL": "Mean Well",
    "RECOM": "Recom", "TRACO": "Traco", "SCHURTER": "Schurter", "BEL": "Bel Fuse",
    "BEL FUSE": "Bel Fuse", "PULSE": "Pulse", "SUMIDA": "Sumida", "BOURNS INC": "Bourns",
    "VISHAY.": "Vishay", "SEMTECH": "Semtech", "ALLEGRO": "Allegro", "POWER INTEGRATIONS": "Power Integrations",
    "MONOLITHIC POWER": "MPS", "MPS": "MPS", "ISSI": "ISSI", "MICRON": "Micron", "SANYO": "Panasonic",
    "RUBYCON": "Rubycon", "LELON": "Lelon", "JAMICON": "Jamicon", "HITANO": "Hitano",
    "CAPXON": "Capxon", "SAMWHA": "Samwha", "EXCON": "Excon", "KYOCERA.": "KYOCERA AVX",
    "C&K": "C&K", "E-SWITCH": "E-Switch", "CUI": "CUI", "MURATA PS": "Murata",
}

# Palavras que indicam linha de especificação, não de PN
_SPEC_HINTS = re.compile(
    r"(=|:|\bconf\.?\b|conforme|desenho|gerber|painel|placa|furo|camada|espessura|cobre|"
    r"m[aá]scara|acabamento|ipc-|aten[cç][aã]o|pel[ií]cula|largura|comprimento|rev\.?|data\b|"
    r"cor\b|face\b|borda|lateral|processo|hotair|utilizar|dimens|cod\.|fab\.:)",
    re.IGNORECASE,
)
_HAS_DIGIT = re.compile(r"\d")
_PN_CHARS = re.compile(r"^[A-Z0-9][A-Z0-9\-_/\.,#+()]*$", re.IGNORECASE)
_MOUSER_PREFIX = re.compile(r"^\d{2,3}-(?=[A-Z0-9])", re.IGNORECASE)


def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def normalize_pn(pn: str) -> str:
    """Forma comparável de PN (maiúsculo, sem espaços)."""
    return re.sub(r"\s+", "", str(pn)).upper()


def match_manufacturer(text: str) -> str | None:
    t = _strip_accents(text).upper().strip(" .-")
    if t in MANUFACTURERS:
        return MANUFACTURERS[t]
    first = t.split()[0] if t.split() else ""
    return MANUFACTURERS.get(first)


@dataclass
class PartNumber:
    pn: str
    fabricante_texto: str
    fabricante: str | None
    linha_original: str


@dataclass
class Componente:
    codigo: str
    descricao: str
    grupo_estoque: str = ""
    grupo_produto: str = ""
    tipo: str = ""
    texto_engenharia: str = ""
    categoria: str = ""
    familia: str = ""            # PASSIVO | SEMICONDUTOR | ELETROMECANICO | OUTRO
    pns: list[PartNumber] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Classificação pela descrição
# ---------------------------------------------------------------------------
_CATEGORIAS = [
    # (regex na descrição, categoria, família)
    (r"^(REDE\s+RES|REDE\s+RESISTIVA|RES(ISTOR)?\.?\s*(DE\s+)?REDE)", "Rede resistiva", "PASSIVO"),
    (r"^(RES\b|RES\.|RESISTOR|R\.\s)", "Resistor", "PASSIVO"),
    (r"^TRIMPOT|^TRIMMER|^POTENCI", "Trimpot/Potenciômetro", "ELETROMECANICO"),
    (r"^(CAP\b|CAP\.|CAPACITOR)", "Capacitor", "PASSIVO"),
    (r"^(INDUTOR|BOBINA|CHOKE)", "Indutor", "PASSIVO"),
    (r"^(FERRITE|FILTRO\s+(SMD|EMI|RF|PTH)|BEAD)", "Ferrite/Filtro", "PASSIVO"),
    (r"^(CRISTAL|OSCILADOR|RESSONADOR)", "Cristal/Oscilador", "PASSIVO"),
    (r"^(FUS[IÍ]VEL|PTC|VARISTOR|NTC|TERMISTOR)", "Proteção", "PASSIVO"),
    (r"^(C\.?\s?I\.?\s|CIRCUITO\s+INTEGRADO|CI\b|MICROCONTROLADOR|MEM[OÓ]RIA|REGULADOR|CONVERSOR\s+(CC|DC)|OPTOACOPLADOR|ISOLADOR)",
     "Circuito integrado", "SEMICONDUTOR"),
    (r"^(DIODO|PONTE\s+RETIF|ZENER|TVS|SUPRESSOR|FOTODIODO|FOTO\s*EMISSOR)", "Diodo", "SEMICONDUTOR"),
    (r"^(TRANSISTOR|MOSFET|IGBT|TRIAC|TIRISTOR|SCR)", "Transistor", "SEMICONDUTOR"),
    (r"^(LED|DISPLAY)", "LED/Display", "SEMICONDUTOR"),
    (r"^(SENSOR|TRANSDUTOR)", "Sensor", "SEMICONDUTOR"),
    (r"^(M[OÓ]DULO|FONTE\s+CHAVEADA)", "Módulo", "SEMICONDUTOR"),
    (r"^(BALUN|TRANSFORMADOR|TRAFO|TR\.\s*FONTE)", "Magnético", "PASSIVO"),
    (r"^(CNT\b|CNT\.|CONECTOR|CONNECTOR|BARRA\s+DE\s+PINO|B\.\s*DE\b|SOQUETE|BORNE|TERMINAL|FLAT\s+CABLE|BASE\s+KK|PORTA\s+FUS)",
     "Conector", "ELETROMECANICO"),
    (r"^(REL[EÉ])", "Relé", "ELETROMECANICO"),
    (r"^(CHAVE|TECLA|BOT[AÃ]O|MICRO\s*CHAVE)", "Chave", "ELETROMECANICO"),
    (r"^(BUZZER|SIRENE|ALTO\s+FALANTE|VENTILADOR|BATERIA)", "Buzzer/Bateria/Ventilador", "ELETROMECANICO"),
]
_CATEGORIAS = [(re.compile(rx, re.IGNORECASE), c, f) for rx, c, f in _CATEGORIAS]

_NAO_COMPONENTE = re.compile(
    r"^(P\.?\s?C\.?\s?I|PCI\b|STENCIL|JIGA|VISOR|DC\d|CJ\.|CONJ|PARAF|PORCA|ARRUELA|ETIQUETA|EMBALAGEM|CABO|FIO\b|"
    r"TUBO|FITA|CAIXA|SUPORTE|ESPA[CÇ]ADOR|CHAPA|CHASSI|DISSIPADOR|LENTE|SELO|ANILHA|REBITE|KIT\b|C[OÓ]PIA|SOLDA)",
    re.IGNORECASE,
)


def classificar(descricao: str) -> tuple[str, str]:
    d = _strip_accents(str(descricao or "")).upper().strip()
    d_acc = str(descricao or "").upper().strip()
    if _NAO_COMPONENTE.search(d) or _NAO_COMPONENTE.search(d_acc):
        return "Não eletrônico", "OUTRO"
    for rx, cat, fam in _CATEGORIAS:
        if rx.search(d) or rx.search(d_acc):
            return cat, fam
    return "Outros", "OUTRO"


# ---------------------------------------------------------------------------
# Extração de PNs
# ---------------------------------------------------------------------------
def _parse_line(line: str) -> PartNumber | None:
    raw = line.strip().strip("*").strip()
    if not raw or len(raw) > 90:
        return None
    s = re.sub(r"^(P/?N|PN|P\.N\.)\s*[:\-]?\s*", "", raw, flags=re.IGNORECASE)

    # Formato "PN - FABRICANTE"
    pn_part, fab_part = None, None
    m = re.match(r"^(.+?)\s+[-–]\s+(.+)$", s)
    if m:
        pn_part, fab_part = m.group(1), m.group(2)
    else:
        toks = s.split()
        if len(toks) == 1:
            # linha só com o PN (fabricante não informado)
            t = toks[0].strip(".,;")
            if (_parece_pn(t) and not _SPEC_HINTS.search(t)):
                return PartNumber(pn=t, fabricante_texto="", fabricante=None, linha_original=raw)
            return None
        # tenta casar o fabricante mais longo no final (até 3 palavras)
        for n in (3, 2, 1):
            if len(toks) > n and match_manufacturer(" ".join(toks[-n:])):
                pn_part, fab_part = " ".join(toks[:-n]), " ".join(toks[-n:])
                break
        # "PN da FABRICANTE PN"  (texto copiado do Mouser)
        if pn_part is None and " da " in s.lower():
            a, b = re.split(r"\s+da\s+", s, maxsplit=1, flags=re.IGNORECASE)
            if match_manufacturer(b):
                pn_part, fab_part = a, b
        if pn_part is None:
            # fabricante desconhecido: aceita "TOKEN PALAVRA" curto
            if len(toks) in (2, 3) and not _SPEC_HINTS.search(s):
                pn_part, fab_part = toks[0], " ".join(toks[1:])
            else:
                return None

    fab_part = re.sub(r"^(da|de|do|fab\.?|fabr\.?)\s+", "", (fab_part or "").strip(), flags=re.IGNORECASE)
    fab_conhecido = match_manufacturer(fab_part or "")
    if not fab_conhecido and _SPEC_HINTS.search(s):
        return None

    pn_toks = pn_part.split()
    # PNs com grupos numéricos separados por espaço (ex.: "430 186 043 716")
    if len(pn_toks) > 1:
        if all(t.isdigit() for t in pn_toks):
            pn = "".join(pn_toks)
        else:
            # pega o token mais "cara de PN"
            cand = [t for t in pn_toks if _HAS_DIGIT.search(t) and len(t) >= 4 and _PN_CHARS.match(t)]
            if len(cand) != 1:
                return None
            pn = cand[0]
    else:
        pn = pn_toks[0] if pn_toks else ""
    pn = pn.strip(".,;")
    pn = _MOUSER_PREFIX.sub("", pn) if re.match(r"^\d{2,3}-[A-Z]", pn, re.I) else pn
    if len(pn) < 3 or len(pn) > 40 or not _PN_CHARS.match(pn):
        return None
    if not _HAS_DIGIT.search(pn) and not (fab_conhecido and "-" in pn and len(pn) >= 5):
        return None
    if not fab_conhecido:
        # fabricante desconhecido: exige palavra alfabética curta
        if not re.match(r"^[A-Za-zÀ-ú&\.\-/ ]{2,25}$", fab_part or ""):
            return None
    return PartNumber(pn=pn, fabricante_texto=(fab_part or "").strip(), fabricante=fab_conhecido,
                      linha_original=raw)


_VALOR = re.compile(r"^(\d+([.,]\d+)?[A-Z]{0,4}\d*|\d+[RKMPNU]\d*[A-Z]?|[A-Z]{1,4}-?\d{1,3}|\d{4})$", re.IGNORECASE)


def _parece_pn(t: str) -> bool:
    """Token isolado com cara de partnumber (letras e números, não é valor/encapsulamento)."""
    t = t.strip(".,;")
    if len(t) < 5 or len(t) > 40 or not _PN_CHARS.match(t):
        return False
    if not (re.search(r"\d", t) and re.search(r"[A-Z]", t, re.IGNORECASE)):
        return False
    if _VALOR.match(t):
        return False
    if re.match(r"^\d+([.,]\d+)?(MHZ|KHZ|HZ|V|VCC|VDC|VAC|A|MA|W|MW|UF|NF|PF|UH|MH|NH|OHM|R|K|PPM|MM|G|VIAS)$", t, re.I):
        return False
    if re.match(r"^(SO|SOT|SOD|SOIC|TSSOP|SSOP|QFN|QFP|LQFP|TQFP|DIP|PDIP|TO|DO|SMA|SMB|SMC|HC|PLCC|MSOP|DFN|BGA|SC)-?\d", t, re.I):
        return False
    return True


def pn_da_descricao(descricao: str) -> PartNumber | None:
    """Último recurso: PN escrito na própria descrição (ex.: 'DIODO PTH 1N4448')."""
    toks = str(descricao or "").split()
    for t in reversed(toks[2:]):
        if _parece_pn(t):
            return PartNumber(pn=t.strip(".,;"), fabricante_texto="", fabricante=None,
                              linha_original=f"(da descrição) {descricao}")
    return None


def extrair_pns(texto_engenharia: str) -> list[PartNumber]:
    if not texto_engenharia or str(texto_engenharia).lower() == "nan":
        return []
    linhas = [l for l in str(texto_engenharia).replace("\r", "").split("\n") if l.strip()]
    out, vistos = [], set()
    for l in linhas[1:]:
        p = _parse_line(l)
        if p and normalize_pn(p.pn) not in vistos:
            vistos.add(normalize_pn(p.pn))
            out.append(p)
    return out


def montar_componente(codigo, descricao, texto_engenharia, grupo_estoque="", grupo_produto="", tipo="") -> Componente:
    cat, fam = classificar(descricao)
    c = Componente(codigo=str(codigo).strip(), descricao=str(descricao or "").strip(),
                   grupo_estoque=str(grupo_estoque or "").strip(), grupo_produto=str(grupo_produto or "").strip(),
                   tipo=str(tipo or "").strip(), texto_engenharia=str(texto_engenharia or ""),
                   categoria=cat, familia=fam)
    if fam != "OUTRO":
        c.pns = extrair_pns(texto_engenharia)
        if not c.pns:
            p = pn_da_descricao(descricao)
            if p:
                c.pns = [p]
    return c
