"""Orquestração da verificação: leitura -> consulta às fontes -> alternativos -> Excel."""
from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from . import alternatives as A
from . import params as P
from . import status as S
from .cache import Cache
from .config import data_dir, pasta_relatorios_padrao
from .parser import Componente, normalize_pn
from .sources.base import CotaEsgotada, FonteIndisponivel
from .sources.demo import Demo
from .sources.digikey import DigiKey
from .sources.mouser import Mouser
from .sources.nexar import Nexar
from .sources.ti import TexasInstruments

ORDEM_FONTES = ["TI (fabricante)", "DigiKey", "Octopart", "Mouser", "Demonstração"]   # prioridade para parâmetros
STATUS_COM_ALTERNATIVO = {S.NRND, S.EOL, S.OBSOLETO}


class Cancelado(Exception):
    pass


class Verificador:
    def __init__(self, cfg: dict, log=None, progresso=None, cancelar: threading.Event | None = None):
        self.cfg = cfg
        self._log_cb = log or (lambda m: None)
        self._prog_cb = progresso or (lambda feito, total, etapa: None)
        self.cancelar = cancelar or threading.Event()
        self.cache = Cache(data_dir() / "dados" / "cache.sqlite", int(cfg.get("validade_cache_dias", 25)))
        logs = data_dir() / "logs"
        logs.mkdir(exist_ok=True)
        self.logger = logging.getLogger("vri")
        if not self.logger.handlers:
            h = logging.FileHandler(logs / f"execucao_{datetime.now():%Y%m}.log", encoding="utf-8")
            h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            self.logger.addHandler(h)
            self.logger.setLevel(logging.INFO)

    def log(self, msg: str):
        self.logger.info(msg)
        self._log_cb(msg)

    def _checar(self):
        if self.cancelar.is_set():
            raise Cancelado()

    # ------------------------------------------------------------------
    def montar_fontes(self):
        if self.cfg.get("modo_demonstracao"):
            return [Demo(self.cfg, self.cache)]
        fontes = [cls(self.cfg, self.cache) for cls in (TexasInstruments, DigiKey, Nexar, Mouser)]
        for f in fontes:
            f.reserva_alternativos = float(self.cfg.get("reserva_cota_alternativos", 0.2))
        ativas = [f for f in fontes if f.cfg.get("ativo", True) and f.configurada()]
        return ativas

    # ------------------------------------------------------------------
    def executar(self, componentes: list[Componente], origem: str) -> dict:
        t0 = time.time()
        fontes = self.montar_fontes()
        if not fontes:
            raise RuntimeError("Nenhuma fonte configurada. Abra Configurações e informe ao menos uma chave "
                               "de API (Mouser, DigiKey ou Octopart) — ou ative o modo demonstração.")
        demo = any(isinstance(f, Demo) for f in fontes)
        self.log(f"Fontes: {', '.join(f.nome for f in fontes)}" + ("  [MODO DEMONSTRAÇÃO]" if demo else ""))

        eletronicos = [c for c in componentes if c.familia != "OUTRO"]
        # índice de todos os PNs cadastrados na VRI -> códigos
        indice: dict[str, set[str]] = defaultdict(set)
        unicos: dict[str, tuple[str, str | None]] = {}
        for c in eletronicos:
            for p in c.pns:
                k = normalize_pn(p.pn)
                indice[k].add(c.codigo)
                unicos.setdefault(k, (p.pn, p.fabricante or p.fabricante_texto or None))
                if demo:
                    fontes[0].descricoes[p.pn.upper()] = (c.descricao, c.categoria)
        self.log(f"{len(componentes)} códigos lidos; {len(eletronicos)} eletrônicos; "
                 f"{len(unicos)} partnumbers únicos para verificar.")

        for f in fontes:
            f.fase_status = True
        resultados = self._consultar_todos(fontes, unicos)
        for f in fontes:
            f.fase_status = False
        consolidados = {k: self._consolidar(resultados.get(k, {})) for k in unicos}

        # ---- alternativos ------------------------------------------------
        cat_por_pn = {}
        for c in eletronicos:
            for p in c.pns:
                cat_por_pn.setdefault(normalize_pn(p.pn), (c.categoria, c.familia, c.descricao))
        status_por_pn = {k: v["status"] for k, v in consolidados.items()}
        pns_do_codigo = {c.codigo: [normalize_pn(p.pn) for p in c.pns] for c in eletronicos}
        alvos = [k for k, v in consolidados.items() if v["status"] in STATUS_COM_ALTERNATIVO]
        self.log(f"Buscando alternativos para {len(alvos)} PNs não ativos...")
        alternativos = {}
        for i, k in enumerate(alvos, 1):
            self._checar()
            self._prog_cb(i, len(alvos), "Buscando alternativos")
            cat, fam, desc = cat_por_pn[k]
            mesmo_codigo = [q for cod in indice.get(k, ()) for q in pns_do_codigo.get(cod, ())
                            if q != k and status_por_pn.get(q) == S.ATIVO]
            if mesmo_codigo and self.cfg.get("pular_busca_alternativo_se_codigo_tem_pn_ativo"):
                alternativos[k] = []
                continue
            try:
                alternativos[k] = self._alternativos(k, unicos[k][0], consolidados[k], resultados.get(k, {}),
                                                     fontes, cat, fam, desc, indice)
            except Cancelado:
                raise
            except Exception as e:                     # não derruba a execução por um PN
                self.logger.exception("alternativo %s", k)
                alternativos[k] = []
                self.log(f"Aviso: falha ao buscar alternativo de {unicos[k][0]}: {e}")

        # ---- relatório ---------------------------------------------------
        from .report import gerar_relatorio
        pendentes = sum(1 for v in consolidados.values() if v["status"] == S.PENDENTE)
        pasta = Path(self.cfg.get("pasta_saida") or pasta_relatorios_padrao())
        pasta.mkdir(parents=True, exist_ok=True)
        arq = pasta / f"VRI_PartStatus_{datetime.now():%Y-%m-%d_%H%M}.xlsx"
        avisos = {f.nome: f.desativada_motivo for f in fontes if f.desativada_motivo}
        resumo = gerar_relatorio(arq, componentes, consolidados, alternativos, status_por_pn, indice,
                                 origem=origem, fontes=[f.nome for f in fontes], demo=demo,
                                 pendentes=pendentes, avisos_fontes=avisos)
        mes = datetime.now().strftime("%Y-%m")
        self.cache.marcar_execucao(mes, pendentes == 0, str(arq))
        resumo.update(arquivo=str(arq), pendentes=pendentes, duracao_min=round((time.time() - t0) / 60, 1))
        self.log(f"Relatório gerado: {arq}")
        if pendentes:
            if avisos:
                self.log(f"{pendentes} PNs ficaram pendentes porque uma fonte falhou "
                         f"({', '.join(avisos)}). Corrija em Configurações > Testar conexão e rode de novo.")
            else:
                self.log(f"{pendentes} PNs ficaram pendentes (cota diária das APIs esgotada). "
                         "Rode novamente amanhã: o que já foi consultado fica guardado.")
        return resumo

    # ------------------------------------------------------------------
    def _consultar_todos(self, fontes, unicos) -> dict:
        """Cada fonte percorre a lista em sua própria thread, no seu ritmo de cota."""
        resultados: dict[str, dict] = defaultdict(dict)
        feito = {f.nome: 0 for f in fontes}
        alvo = {f.nome: [(k, v) for k, v in unicos.items() if f.atende(v[1])] for f in fontes}
        total = sum(len(v) for v in alvo.values()) or 1
        lock = threading.Lock()

        def worker(fonte):
            avisou_cota = False
            erros_seguidos, ultimo_erro = 0, ""
            for k, (pn, fab) in alvo[fonte.nome]:
                if self.cancelar.is_set():
                    return
                info = None
                if not avisou_cota and not fonte.desativada_motivo:
                    try:
                        info = fonte.consultar(pn, fab)
                    except CotaEsgotada:
                        avisou_cota = True
                        self.log(f"{fonte.nome}: cota diária esgotada — PNs restantes ficam pendentes nesta fonte.")
                    except FonteIndisponivel as e:
                        self.log(f"⚠ {e} — consultas nesta fonte interrompidas.")
                    except Exception as e:
                        msg = str(e)[:200]
                        erros_seguidos = erros_seguidos + 1 if msg == ultimo_erro else 1
                        ultimo_erro = msg
                        if erros_seguidos <= 3:
                            self.logger.exception("%s %s", fonte.nome, pn)
                        if erros_seguidos >= 15:
                            fonte.desativada_motivo = f"o mesmo erro se repetiu 15 vezes: {msg}"
                            self.log(f"⚠ {fonte.nome}: {fonte.desativada_motivo} — consultas interrompidas.")
                        info = {"fonte": fonte.nome, "erro": msg, "status": S.PENDENTE}
                    else:
                        erros_seguidos = 0
                else:
                    # só cache (sem gastar cota)
                    info = fonte.cache.get(fonte.nome, "pn:" + k)
                if info is None:
                    info = {"fonte": fonte.nome, "status": S.PENDENTE}
                with lock:
                    resultados[k][fonte.nome] = info
                    feito[fonte.nome] += 1
                    n = sum(feito.values())
                if n % 5 == 0 or n == total:
                    self._prog_cb(n, total, "Consultando ciclo de vida")

        threads = [threading.Thread(target=worker, args=(f,), daemon=True) for f in fontes]
        for t in threads:
            t.start()
        for t in threads:
            while t.is_alive():
                t.join(0.5)
        self._checar()
        return resultados

    def _consolidar(self, por_fonte: dict) -> dict:
        st = {f: i.get("status", S.PENDENTE) for f, i in por_fonte.items()}
        final, diverge = S.consolidar(st)
        # o status publicado pelo próprio fabricante prevalece sobre os distribuidores
        fab = por_fonte.get("TI (fabricante)")
        if fab and fab.get("encontrado") and fab.get("status") in S.GRAVIDADE:
            outros = {v for f, v in st.items() if f != "TI (fabricante)" and v in S.GRAVIDADE}
            final, diverge = fab["status"], bool(outros - {fab["status"]})
        params, cats = {}, {}
        datasheet = url = fabricante = ""
        for nome in ORDEM_FONTES:
            i = por_fonte.get(nome)
            if not i or not i.get("encontrado"):
                continue
            for k2, v in (i.get("parametros") or {}).items():
                params.setdefault(k2, v)
            if i.get("categoria"):
                cats[nome] = i["categoria"]
            datasheet = datasheet or i.get("datasheet", "")
            url = url or i.get("url", "")
            fabricante = fabricante or i.get("fabricante", "")
        return {"status": final, "divergencia": diverge, "por_fonte": por_fonte, "parametros": params,
                "categorias": cats, "datasheet": datasheet, "url": url, "fabricante": fabricante}

    def _alternativos(self, k, pn, cons, por_fonte, fontes, categoria, familia, descricao, indice) -> list[dict]:
        orig = {"parametros": dict(cons["parametros"]), "categorias": cons["categorias"]}
        for k2, v in P.parametros_da_descricao(descricao, categoria).items():
            orig["parametros"].setdefault(k2, v)
        fonte_por_nome = {f.nome: f for f in fontes}
        candidatos: list[tuple[dict, bool | None, str]] = []    # (info, pin_a_pin, origem)
        pendentes_consulta: list[dict] = []

        # 1) substitutos indicados pelas fontes
        for nome, info in por_fonte.items():
            for s in info.get("substitutos") or []:
                if s.get("_info"):
                    candidatos.append((s["_info"], s.get("pin_a_pin"), s.get("tipo", "")))
                else:
                    pendentes_consulta.append(s)
        fab_pn = cons.get("fabricante") or None
        for f in fontes:
            if f.desativada_motivo or f.cota_restante() <= 0 or not f.atende(fab_pn):
                continue
            try:
                pendentes_consulta += f.substitutos(pn)
            except (CotaEsgotada, FonteIndisponivel):
                pass

        # 2) busca paramétrica para passivos
        palavras = A.palavras_busca(orig, categoria) if categoria in A.GRANDEZA_PRINCIPAL else None
        if palavras:
            for f in fontes:
                if f.desativada_motivo or f.cota_restante() <= 0:
                    continue
                try:
                    for info in f.buscar(palavras):
                        candidatos.append((info, None, f"Busca paramétrica ({f.nome})"))
                except (CotaEsgotada, FonteIndisponivel):
                    pass

        # 3) completa dados dos substitutos que vieram só com o PN
        limite = int(self.cfg.get("max_alternativos_por_pn", 3)) * 3
        vistos = set()
        for s in pendentes_consulta:
            m = normalize_pn(s.get("mpn", ""))
            if not m or m in vistos or len(vistos) >= limite:
                continue
            vistos.add(m)
            f = fonte_por_nome.get(s.get("fonte")) or fontes[0]
            if f.desativada_motivo:
                continue
            try:
                info = f.consultar(s["mpn"], s.get("fabricante") or None)
            except (CotaEsgotada, FonteIndisponivel):
                continue
            if info.get("encontrado"):
                candidatos.append((info, s.get("pin_a_pin"), s.get("tipo", "")))

        # 4) avalia pela regra
        sugestoes, ja = [], {k}
        for info, pin, origem in candidatos:
            m = normalize_pn(info.get("mpn", ""))
            if not m or m in ja:
                continue
            av = A.avaliar(orig, info, categoria, familia, pin)
            if not av.aceito:
                continue
            ja.add(m)
            sugestoes.append({"mpn": info.get("mpn"), "fabricante": info.get("fabricante", ""),
                              "classe": av.classe, "criterios": ", ".join(av.criterios),
                              "origem": origem, "fonte": info.get("fonte", ""),
                              "estoque": info.get("estoque"), "datasheet": info.get("datasheet", ""),
                              "url": info.get("url", ""),
                              "ja_cadastrado": sorted(indice.get(m, []))})
        return A.ordenar(sugestoes)[: int(self.cfg.get("max_alternativos_por_pn", 3))]
