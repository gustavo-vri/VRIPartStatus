"""Cache local (SQLite) das consultas e controle de cota diária por fonte.

Com ~20 mil PNs e cotas gratuitas de ~1000 consultas/dia, a verificação
mensal pode levar alguns dias. O cache guarda cada resposta; uma nova
execução só consulta o que ainda não foi consultado (ou ficou velho).
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from datetime import date
from pathlib import Path


class Cache:
    def __init__(self, path: Path, validade_dias: int = 25):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.validade = validade_dias * 86400
        self._lock = threading.Lock()
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS consultas (fonte TEXT, chave TEXT, ts REAL, dados TEXT,"
                        " PRIMARY KEY (fonte, chave))")
        self.db.execute("CREATE TABLE IF NOT EXISTS cota (fonte TEXT, dia TEXT, usados INTEGER,"
                        " PRIMARY KEY (fonte, dia))")
        self.db.execute("CREATE TABLE IF NOT EXISTS execucoes (mes TEXT PRIMARY KEY, concluida INTEGER,"
                        " relatorio TEXT, ts REAL)")
        self.db.commit()

    # ---- respostas -------------------------------------------------------
    def get(self, fonte: str, chave: str):
        with self._lock:
            r = self.db.execute("SELECT ts, dados FROM consultas WHERE fonte=? AND chave=?",
                                (fonte, chave)).fetchone()
        if not r or time.time() - r[0] > self.validade:
            return None
        return json.loads(r[1])

    def put(self, fonte: str, chave: str, dados) -> None:
        with self._lock:
            self.db.execute("INSERT OR REPLACE INTO consultas VALUES (?,?,?,?)",
                            (fonte, chave, time.time(), json.dumps(dados, ensure_ascii=False)))
            self.db.commit()

    # ---- cota ------------------------------------------------------------
    def usados_hoje(self, fonte: str) -> int:
        with self._lock:
            r = self.db.execute("SELECT usados FROM cota WHERE fonte=? AND dia=?",
                                (fonte, date.today().isoformat())).fetchone()
        return r[0] if r else 0

    def registrar_uso(self, fonte: str, n: int = 1) -> None:
        dia = date.today().isoformat()
        with self._lock:
            self.db.execute("INSERT INTO cota VALUES (?,?,?) ON CONFLICT(fonte, dia) DO UPDATE SET usados=usados+?",
                            (fonte, dia, n, n))
            self.db.commit()

    # ---- controle mensal (modo automático) -------------------------------
    def execucao_mes(self, mes: str):
        with self._lock:
            return self.db.execute("SELECT concluida, relatorio FROM execucoes WHERE mes=?", (mes,)).fetchone()

    def marcar_execucao(self, mes: str, concluida: bool, relatorio: str) -> None:
        with self._lock:
            self.db.execute("INSERT OR REPLACE INTO execucoes VALUES (?,?,?,?)",
                            (mes, int(concluida), relatorio, time.time()))
            self.db.commit()
