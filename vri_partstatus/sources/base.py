"""Base comum das fontes de dados (distribuidores/agregadores)."""
from __future__ import annotations

import threading
import time

import requests

from ..cache import Cache
from ..parser import normalize_pn
from .. import params as P
from .. import status as S


class CotaEsgotada(Exception):
    pass


class FonteIndisponivel(Exception):
    pass


def info_vazia(fonte: str, encontrado: bool = False) -> dict:
    return {"fonte": fonte, "encontrado": encontrado, "mpn": "", "fabricante": "", "status_bruto": "",
            "status": S.NAO_ENCONTRADO if not encontrado else S.DESCONHECIDO, "descricao": "",
            "categoria": "", "parametros": {}, "datasheet": "", "url": "", "substitutos": [],
            "estoque": None}


class Fonte:
    nome = "base"
    chave_cfg = "base"
    fabricantes: set | None = None      # fonte de fabricante: só consulta PNs destes fabricantes
    autoridade_fabricante = False       # status desta fonte prevalece sobre distribuidores

    def __init__(self, cfg: dict, cache: Cache):
        self.cfg = cfg.get(self.chave_cfg, {})
        self.cache = cache
        self.sess = requests.Session()
        self.sess.headers["User-Agent"] = "VRI-PartStatus/1.0"
        self._lock = threading.Lock()
        self._ultimo = 0.0
        self.erros_seguidos = 0
        self.desativada_motivo = ""
        self.fase_status = False            # True durante a consulta de status (respeita a reserva)

    # ------------------------------------------------------------------
    def configurada(self) -> bool:
        return False

    def ativa(self) -> bool:
        return bool(self.cfg.get("ativo", True)) and self.configurada() and not self.desativada_motivo

    def cota_restante(self) -> int:
        limite = int(self.cfg.get("limite_diario", 1000))
        if self.fase_status:
            # guarda parte da cota do dia para a busca de alternativos
            limite = int(limite * (1 - float(self.reserva_alternativos)))
        return limite - self.cache.usados_hoje(self.nome)

    reserva_alternativos = 0.2

    def atende(self, fabricante: str | None) -> bool:
        return not self.fabricantes or (fabricante or "") in self.fabricantes

    def _aguardar(self):
        """Respeita o limite de requisições por minuto e a cota diária."""
        teste = getattr(self, "_modo_teste", False)
        if not teste and self.cota_restante() <= 0:
            raise CotaEsgotada(self.nome)
        intervalo = 60.0 / max(1, int(self.cfg.get("por_minuto", 30)))
        with self._lock:
            espera = self._ultimo + intervalo - time.time()
            if espera > 0:
                time.sleep(espera)
            self._ultimo = time.time()
        if not teste:
            self.cache.registrar_uso(self.nome)

    def _req(self, metodo: str, url: str, tentativas: int = 3, **kw) -> requests.Response:
        kw.setdefault("timeout", 30)
        for i in range(tentativas):
            self._aguardar()
            try:
                r = self.sess.request(metodo, url, **kw)
            except requests.RequestException as e:
                if i == tentativas - 1:
                    self._falha(str(e))
                    raise FonteIndisponivel(f"{self.nome}: {e}")
                time.sleep(3 * (i + 1))
                continue
            if r.status_code == 429:
                time.sleep(20 * (i + 1))
                continue
            if r.status_code >= 500 and i < tentativas - 1:
                time.sleep(5 * (i + 1))
                continue
            if r.status_code in (401, 403):
                self.desativada_motivo = f"acesso negado (HTTP {r.status_code}) — verifique as credenciais"
                raise FonteIndisponivel(f"{self.nome}: {self.desativada_motivo}")
            self.erros_seguidos = 0
            return r
        raise FonteIndisponivel(f"{self.nome}: muitas tentativas sem sucesso")

    def _falha(self, msg: str):
        self.erros_seguidos += 1
        if self.erros_seguidos >= 8:
            self.desativada_motivo = f"sem resposta ({msg[:80]})"

    # ------------------------------------------------------------------
    PN_TESTE = "RC0603FR-0710KL"          # resistor Yageo comum, existe em todas as fontes

    def testar(self) -> tuple[bool, str]:
        """Faz uma consulta real (sem usar cache nem cota) e diz se a conexão funciona."""
        if not self.configurada():
            return False, "chave não informada"
        self.desativada_motivo = ""
        self._modo_teste = True
        try:
            info = self._consultar(self.PN_TESTE, "Yageo")
        except Exception as e:
            return False, self.desativada_motivo or str(e)[:160]
        finally:
            self._modo_teste = False
        if self.desativada_motivo:
            return False, self.desativada_motivo
        if info.get("encontrado"):
            st = info.get("status_bruto") or info.get("status")
            return True, f"conectado ✓  (teste {info.get('mpn')}: {st})"
        return True, "conectado ✓  (a API respondeu; PN de teste não encontrado)"

    def consultar(self, pn: str, fabricante: str | None = None) -> dict:
        chave = normalize_pn(pn)
        em_cache = self.cache.get(self.nome, "pn:" + chave)
        if em_cache is not None:
            return em_cache
        info = self._consultar(pn, fabricante)
        self.cache.put(self.nome, "pn:" + chave, info)
        return info

    def substitutos(self, pn: str) -> list[dict]:
        """Substitutos sugeridos pela fonte (lista de dicts com mpn, fabricante, tipo)."""
        chave = normalize_pn(pn)
        em_cache = self.cache.get(self.nome, "sub:" + chave)
        if em_cache is not None:
            return em_cache
        out = self._substitutos(pn)
        self.cache.put(self.nome, "sub:" + chave, out)
        return out

    def buscar(self, palavras: str) -> list[dict]:
        """Busca por palavras-chave (para achar equivalentes de passivos)."""
        chave = palavras.strip().upper()
        em_cache = self.cache.get(self.nome, "kw:" + chave)
        if em_cache is not None:
            return em_cache
        out = self._buscar(palavras)
        self.cache.put(self.nome, "kw:" + chave, out)
        return out

    # implementadas pelas fontes
    def _consultar(self, pn, fabricante) -> dict:
        raise NotImplementedError

    def _substitutos(self, pn) -> list[dict]:
        return []

    def _buscar(self, palavras) -> list[dict]:
        return []

    # ------------------------------------------------------------------
    @staticmethod
    def escolher(candidatos: list[dict], pn: str, fabricante: str | None) -> dict | None:
        """Escolhe o resultado que corresponde ao PN (exato > prefixo), preferindo o fabricante."""
        alvo = normalize_pn(pn)
        def pontua(c):
            m = normalize_pn(c.get("mpn", ""))
            s = 0
            if m == alvo:
                s += 100
            elif m.startswith(alvo) or alvo.startswith(m):
                s += 50 - abs(len(m) - len(alvo))
            else:
                return -1
            if fabricante and fabricante.split()[0].lower() in (c.get("fabricante") or "").lower():
                s += 20
            return s
        melhores = sorted(((pontua(c), c) for c in candidatos), key=lambda x: -x[0])
        return melhores[0][1] if melhores and melhores[0][0] > 0 else None

    @staticmethod
    def completar_parametros(info: dict) -> dict:
        """Completa parâmetros faltantes a partir da descrição do distribuidor."""
        extra = P.parametros_da_descricao(info.get("descricao", ""))
        for k, v in extra.items():
            info["parametros"].setdefault(k, v)
        return info
