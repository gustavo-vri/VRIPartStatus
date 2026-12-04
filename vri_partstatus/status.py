"""Normalização e consolidação do status de ciclo de vida."""
from __future__ import annotations

ATIVO = "ATIVO"
NRND = "NRND"
EOL = "EOL"
OBSOLETO = "OBSOLETO"
DESCONHECIDO = "DESCONHECIDO"
NAO_ENCONTRADO = "NAO_ENCONTRADO"
PENDENTE = "PENDENTE"

ROTULO = {
    ATIVO: "Ativo",
    NRND: "Não recomendado p/ novos projetos (NRND)",
    EOL: "Fim de vida (EOL / Last Time Buy)",
    OBSOLETO: "Obsoleto",
    DESCONHECIDO: "Status não informado pelas fontes",
    NAO_ENCONTRADO: "PN não encontrado nas fontes",
    PENDENTE: "Pendente (cota diária esgotada / sem fonte)",
}

# gravidade para consolidar (maior = pior)
GRAVIDADE = {ATIVO: 1, NRND: 2, EOL: 3, OBSOLETO: 4}

# cor da célula (fundo, fonte)
CORES = {
    ATIVO: ("92D050", "000000"),          # verde
    NRND: ("FFC000", "000000"),           # laranja
    EOL: ("FFC000", "000000"),            # laranja
    OBSOLETO: ("FF0000", "FFFFFF"),       # vermelho
    DESCONHECIDO: ("FFC000", "000000"),   # laranja (não confirmado ativo)
    NAO_ENCONTRADO: ("D9D9D9", "000000"), # cinza: revisar PN
    PENDENTE: ("D9D9D9", "000000"),
}


def normalizar(bruto: str | None, encontrado: bool = True, fonte: str = "") -> str:
    """Converte o texto de status de cada fonte para a escala única."""
    if not encontrado:
        return NAO_ENCONTRADO
    s = (bruto or "").strip().lower()
    if not s:
        # Mouser deixa LifecycleStatus vazio para peças em produção normal
        return ATIVO if fonte == "Mouser" else DESCONHECIDO
    if "obsolete" in s or "obsoleto" in s or s in ("discontinued", "discontinued by manufacturer", "inactive"):
        return OBSOLETO
    if s == "preview":
        return DESCONHECIDO
    if "lifebuy" in s or "lifetime buy" in s or "last time" in s or "end of life" in s or s in ("eol", "ltb") or "eol" in s.split():
        return EOL
    if "not for new" in s or "not recommended" in s or "nrnd" in s:
        return NRND
    if "discontinued at" in s:
        # descontinuado só no distribuidor: não é status do fabricante
        return DESCONHECIDO
    if s in ("active", "production", "new product", "new", "preliminary", "in production",
             "ativo", "mass production") or "active" in s or "production" in s or "new product" in s:
        return ATIVO
    return DESCONHECIDO


def consolidar(status_por_fonte: dict[str, str]) -> tuple[str, bool]:
    """Status final = o mais grave informado (postura conservadora).

    Retorna (status, divergencia). Divergência = fontes discordam.
    """
    validos = {f: s for f, s in status_por_fonte.items() if s in GRAVIDADE}
    if validos:
        final = max(validos.values(), key=lambda s: GRAVIDADE[s])
        return final, len(set(validos.values())) > 1
    vals = set(status_por_fonte.values())
    if DESCONHECIDO in vals:
        return DESCONHECIDO, False
    if vals and vals <= {NAO_ENCONTRADO}:
        return NAO_ENCONTRADO, False
    return PENDENTE, False
