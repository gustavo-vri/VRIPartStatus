"""VRI PartStatus — interface gráfica e modo automático.

Uso:
    python app.py                  abre a interface
    python app.py --auto           execução agendada (sem janela), 1x por mês
    python app.py --auto --excel "C:\\caminho\\planilha.xls"
"""
from __future__ import annotations

import argparse
import os
import queue
import subprocess
import sys
import threading
import webbrowser
from datetime import datetime
from pathlib import Path

from vri_partstatus import config as C
from vri_partstatus.status import CORES, ATIVO, NRND, OBSOLETO, NAO_ENCONTRADO

AZUL = "#1F3864"
AZUL_CLARO = "#2E5597"
FUNDO = "#F3F5F9"


def abrir_arquivo(caminho: str):
    if sys.platform.startswith("win"):
        os.startfile(caminho)  # noqa
    elif sys.platform == "darwin":
        subprocess.Popen(["open", caminho])
    else:
        subprocess.Popen(["xdg-open", caminho])


def carregar_componentes(cfg, origem: str, planilha: str | None, log):
    grupos = [g.strip() for g in str(cfg.get("grupos_estoque", "")).replace(";", ",").split(",") if g.strip()]
    if origem == "totvs":
        from vri_partstatus.totvs import Totvs
        log("Conectando ao TOTVS...")
        comps = Totvs(cfg).produtos(progresso=log, grupos_estoque=grupos,
                                    somente_comprados=cfg.get("somente_comprados", True))
        return comps, f"TOTVS ({cfg['totvs']['url_base']})"
    from vri_partstatus.excel_input import ler_planilha
    log(f"Lendo planilha {Path(planilha).name}...")
    comps = ler_planilha(planilha, grupos, cfg.get("somente_comprados", True))
    return comps, Path(planilha).name


def testar_fonte(cfg: dict, chave: str) -> tuple[bool, str]:
    """Faz uma consulta real de teste na fonte (não gasta a cota do programa)."""
    from vri_partstatus.cache import Cache
    from vri_partstatus.sources.digikey import DigiKey
    from vri_partstatus.sources.mouser import Mouser
    from vri_partstatus.sources.nexar import Nexar
    from vri_partstatus.sources.ti import TexasInstruments
    cls = {"mouser": Mouser, "digikey": DigiKey, "nexar": Nexar, "ti": TexasInstruments}[chave]
    cache = Cache(C.data_dir() / "dados" / "cache.sqlite", 1)
    try:
        return cls(cfg, cache).testar()
    except Exception as e:
        return False, str(e)[:160]


# ===========================================================================
# Modo automático (Agendador de Tarefas do Windows)
# ===========================================================================
def modo_automatico(args) -> int:
    from vri_partstatus.engine import Verificador
    cfg = C.load()
    v = Verificador(cfg, log=print)
    mes = datetime.now().strftime("%Y-%m")
    feito = v.cache.execucao_mes(mes)
    if feito and feito[0] and not args.forcar:
        v.log(f"Verificação de {mes} já concluída ({feito[1]}). Nada a fazer.")
        return 0
    origem = "excel" if args.excel else cfg.get("origem_automatica", "totvs")
    planilha = args.excel or cfg.get("planilha_automatica", "")
    try:
        comps, nome = carregar_componentes(cfg, origem, planilha, v.log)
        r = v.executar(comps, nome)
        v.log(f"Concluído: {r}")
        return 0
    except Exception as e:
        v.logger.exception("falha no modo automático")
        v.log(f"ERRO: {e}")
        return 1


# ===========================================================================
# Interface gráfica
# ===========================================================================
def iniciar_interface():
    import customtkinter as ctk
    from PIL import Image

    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")

    class Card(ctk.CTkFrame):
        def __init__(self, master, titulo, **kw):
            super().__init__(master, fg_color="white", corner_radius=12, border_width=1, border_color="#DDE3EE", **kw)
            ctk.CTkLabel(self, text=titulo, font=ctk.CTkFont(size=14, weight="bold"), text_color=AZUL
                         ).pack(anchor="w", padx=16, pady=(12, 6))

    class Indicador(ctk.CTkFrame):
        def __init__(self, master, titulo, cor_status):
            bg, fg = CORES[cor_status]
            super().__init__(master, fg_color=f"#{bg}", corner_radius=12)
            self.valor = ctk.CTkLabel(self, text="–", font=ctk.CTkFont(size=28, weight="bold"), text_color=f"#{fg}")
            self.valor.pack(padx=14, pady=(10, 0))
            ctk.CTkLabel(self, text=titulo, font=ctk.CTkFont(size=12), text_color=f"#{fg}").pack(padx=14, pady=(0, 10))

    class Configuracoes(ctk.CTkToplevel):
        def __init__(self, app):
            super().__init__(app)
            self.app = app
            self.title("Configurações — VRI PartStatus")
            self.geometry("720x620")
            self.configure(fg_color=FUNDO)
            self.transient(app)
            self.grab_set()
            cfg = app.cfg
            self.campos = {}
            tabs = ctk.CTkTabview(self, fg_color="white", segmented_button_selected_color=AZUL)
            tabs.pack(fill="both", expand=True, padx=14, pady=(14, 6))
            t1, t2, t3 = tabs.add("Fontes (APIs)"), tabs.add("TOTVS"), tabs.add("Geral")

            def campo(pai, rotulo, chave, valor, segredo=False, largura=420):
                f = ctk.CTkFrame(pai, fg_color="transparent")
                f.pack(fill="x", padx=10, pady=3)
                ctk.CTkLabel(f, text=rotulo, width=180, anchor="w").pack(side="left")
                e = ctk.CTkEntry(f, width=largura, show="•" if segredo else "")
                e.insert(0, "" if valor is None else str(valor))
                e.pack(side="left")
                self.campos[chave] = e

            def linha_teste(pai, chave):
                f = ctk.CTkFrame(pai, fg_color="transparent")
                f.pack(fill="x", padx=10, pady=(4, 2))
                lb = ctk.CTkLabel(f, text="", anchor="w", wraplength=440, justify="left")
                ctk.CTkButton(f, text="Testar conexão", width=130, height=28, fg_color=AZUL_CLARO,
                              command=lambda: self.testar_fonte(chave, lb)).pack(side="left", padx=(180, 10))
                lb.pack(side="left", fill="x", expand=True)

            def titulo(pai, txt, link=None):
                f = ctk.CTkFrame(pai, fg_color="transparent")
                f.pack(fill="x", padx=10, pady=(12, 2))
                ctk.CTkLabel(f, text=txt, font=ctk.CTkFont(weight="bold"), text_color=AZUL).pack(side="left")
                if link:
                    b = ctk.CTkButton(f, text="como obter a chave ↗", width=150, height=24, fg_color="transparent",
                                      text_color=AZUL_CLARO, hover_color="#E8EEF8",
                                      command=lambda: webbrowser.open(link))
                    b.pack(side="right")

            sc = ctk.CTkScrollableFrame(t1, fg_color="white")
            sc.pack(fill="both", expand=True)
            titulo(sc, "Mouser", "https://www.mouser.com/api-hub/")
            campo(sc, "API Key (Search)", "mouser.api_key", cfg["mouser"]["api_key"], True)
            campo(sc, "Limite diário", "mouser.limite_diario", cfg["mouser"]["limite_diario"], largura=100)
            linha_teste(sc, "mouser")
            titulo(sc, "DigiKey", "https://developer.digikey.com/")
            campo(sc, "Client ID", "digikey.client_id", cfg["digikey"]["client_id"])
            campo(sc, "Client Secret", "digikey.client_secret", cfg["digikey"]["client_secret"], True)
            campo(sc, "Limite diário", "digikey.limite_diario", cfg["digikey"]["limite_diario"], largura=100)
            linha_teste(sc, "digikey")
            titulo(sc, "Octopart (Nexar)", "https://portal.nexar.com/")
            campo(sc, "Client ID", "nexar.client_id", cfg["nexar"]["client_id"])
            campo(sc, "Client Secret", "nexar.client_secret", cfg["nexar"]["client_secret"], True)
            campo(sc, "Limite diário", "nexar.limite_diario", cfg["nexar"]["limite_diario"], largura=100)
            linha_teste(sc, "nexar")
            titulo(sc, "Texas Instruments — site do fabricante", "https://www.ti.com/developer-api/overview.html")
            campo(sc, "Client ID", "ti.client_id", cfg["ti"]["client_id"])
            campo(sc, "Client Secret", "ti.client_secret", cfg["ti"]["client_secret"], True)
            linha_teste(sc, "ti")
            ctk.CTkLabel(sc, text="A TI precisa aprovar o acesso (conta my.ti.com > portal de API > Product information API).",
                         text_color="gray40").pack(anchor="w", padx=10)
            ctk.CTkLabel(sc, text="As chaves ficam guardadas no Gerenciador de Credenciais do Windows.",
                         text_color="gray40").pack(anchor="w", padx=10, pady=(12, 4))

            tc = cfg["totvs"]
            titulo(t2, "Conexão REST do Protheus")
            campo(t2, "URL base", "totvs.url_base", tc["url_base"])
            campo(t2, "Autenticação (basic/oauth2)", "totvs.autenticacao", tc["autenticacao"], largura=120)
            campo(t2, "Usuário", "totvs.usuario", tc["usuario"], largura=220)
            campo(t2, "Senha", "totvs.password", tc["password"], True, largura=220)
            campo(t2, "Endpoint", "totvs.endpoint", tc["endpoint"])
            titulo(t2, "Nomes dos campos retornados")
            for k, rot in [("codigo", "Código"), ("descricao", "Descrição"), ("tipo", "Tipo"),
                           ("grupo_estoque", "Grupo de estoque"), ("bloqueado", "Bloqueado (1 = sim)"),
                           ("texto_engenharia", "Texto Engenharia")]:
                campo(t2, rot, f"totvs.campos.{k}", tc["campos"].get(k, ""), largura=220)
            ctk.CTkLabel(t2, text="Parâmetros avançados (filtros do endpoint) ficam no arquivo config.json.",
                         text_color="gray40").pack(anchor="w", padx=10, pady=6)
            ctk.CTkButton(t2, text="Testar conexão", fg_color=AZUL, command=self.testar_totvs).pack(anchor="w", padx=10)

            titulo(t3, "Geral")
            campo(t3, "Pasta dos relatórios", "pasta_saida", cfg["pasta_saida"])
            campo(t3, "Validade do cache (dias)", "validade_cache_dias", cfg["validade_cache_dias"], largura=100)
            campo(t3, "Alternativos por PN", "max_alternativos_por_pn", cfg["max_alternativos_por_pn"], largura=100)
            campo(t3, "Origem no modo automático", "origem_automatica", cfg.get("origem_automatica", "totvs"),
                  largura=120)
            campo(t3, "Planilha p/ modo automático", "planilha_automatica", cfg.get("planilha_automatica", ""))
            self.pular = ctk.CTkCheckBox(t3, text="Não buscar alternativo externo se o código já tem outro PN ativo "
                                                  "(economiza cota)")
            if cfg.get("pular_busca_alternativo_se_codigo_tem_pn_ativo"):
                self.pular.select()
            self.pular.pack(anchor="w", padx=10, pady=10)

            rod = ctk.CTkFrame(self, fg_color="transparent")
            rod.pack(fill="x", padx=14, pady=(0, 14))
            ctk.CTkButton(rod, text="Salvar", fg_color=AZUL, command=self.salvar).pack(side="right")
            ctk.CTkButton(rod, text="Cancelar", fg_color="gray60", command=self.destroy).pack(side="right", padx=8)

        def _aplicar(self):
            cfg = self.app.cfg
            for chave, e in self.campos.items():
                v = e.get().strip()
                partes = chave.split(".")
                alvo = cfg
                for p in partes[:-1]:
                    alvo = alvo.setdefault(p, {})
                antigo = alvo.get(partes[-1])
                if isinstance(antigo, bool):
                    v = v.lower() in ("1", "true", "sim")
                elif isinstance(antigo, int):
                    try:
                        v = int(v)
                    except ValueError:
                        v = antigo
                alvo[partes[-1]] = v
            cfg["pular_busca_alternativo_se_codigo_tem_pn_ativo"] = bool(self.pular.get())

        def salvar(self):
            self._aplicar()
            C.save(self.app.cfg)
            self.app.atualizar_fontes()
            self.destroy()

        def testar_fonte(self, chave, rotulo):
            self._aplicar()
            rotulo.configure(text="testando…", text_color="gray40")
            cfg = self.app.cfg

            def rodar():
                ok, msg = testar_fonte(cfg, chave)
                self.after(0, lambda: rotulo.configure(text=msg, text_color="#2E7D32" if ok else "#C00000"))
                self.app.after(0, lambda: self.app.mostrar_teste(chave, ok, msg))
            threading.Thread(target=rodar, daemon=True).start()

        def testar_totvs(self):
            self._aplicar()
            try:
                from vri_partstatus.totvs import Totvs
                msg = Totvs(self.app.cfg).testar()
            except Exception as e:
                msg = f"Falha: {e}"
            from tkinter import messagebox
            messagebox.showinfo("Teste TOTVS", msg, parent=self)

    class App(ctk.CTk):
        def __init__(self):
            super().__init__()
            self.cfg = C.load()
            self.fila: queue.Queue = queue.Queue()
            self.cancelar = threading.Event()
            self.ultimo_relatorio = None
            self.title("VRI PartStatus")
            self.geometry("1180x760")
            self.minsize(1040, 680)
            self.configure(fg_color=FUNDO)
            try:
                if sys.platform.startswith("win"):
                    self.iconbitmap(str(C.resource("assets/icone.ico")))
            except Exception:
                pass
            self._montar()
            self.after(150, self._consumir_fila)

        # ---------------- layout ----------------
        def _montar(self):
            topo = ctk.CTkFrame(self, fg_color="white", corner_radius=0, height=96)
            topo.pack(fill="x")
            logo_path = C.resource("assets/logo_vri.png")
            if not logo_path.exists():
                logo_path = C.resource("assets/logo_placeholder.png")
            try:
                img = Image.open(logo_path)
                h = 64
                w = int(img.width * h / img.height)
                self.logo = ctk.CTkImage(light_image=img, size=(w, h))
                ctk.CTkLabel(topo, image=self.logo, text="").pack(side="left", padx=(22, 14), pady=14)
            except Exception:
                ctk.CTkLabel(topo, text="VRI", font=ctk.CTkFont(size=36, weight="bold"),
                             text_color=AZUL).pack(side="left", padx=22)
            tt = ctk.CTkFrame(topo, fg_color="transparent")
            tt.pack(side="left", pady=14)
            ctk.CTkLabel(tt, text="PartStatus", font=ctk.CTkFont(size=26, weight="bold"), text_color=AZUL
                         ).pack(anchor="w")
            ctk.CTkLabel(tt, text="Ciclo de vida dos partnumbers dos componentes", text_color="gray40",
                         font=ctk.CTkFont(size=13)).pack(anchor="w")
            ctk.CTkButton(topo, text="⚙  Configurações", width=150, height=36, fg_color=AZUL,
                          hover_color=AZUL_CLARO, command=lambda: Configuracoes(self)).pack(side="right", padx=22)
            ctk.CTkFrame(self, fg_color=AZUL, height=4, corner_radius=0).pack(fill="x")

            corpo = ctk.CTkFrame(self, fg_color="transparent")
            corpo.pack(fill="both", expand=True, padx=18, pady=16)
            esq = ctk.CTkFrame(corpo, fg_color="transparent", width=430)
            esq.pack(side="left", fill="y", padx=(0, 14))
            esq.pack_propagate(False)
            dir_ = ctk.CTkFrame(corpo, fg_color="transparent")
            dir_.pack(side="left", fill="both", expand=True)

            # 1. origem
            c1 = Card(esq, "1  Origem dos códigos")
            c1.pack(fill="x", pady=(0, 10))
            self.origem = ctk.CTkSegmentedButton(c1, values=["Planilha Excel", "TOTVS (API)"],
                                                 selected_color=AZUL, command=self._trocar_origem)
            self.origem.set("Planilha Excel")
            self.origem.pack(fill="x", padx=16, pady=(0, 8))
            self.f_excel = ctk.CTkFrame(c1, fg_color="transparent")
            self.ent_planilha = ctk.CTkEntry(self.f_excel, placeholder_text="Selecione a planilha (.xls, .xlsx, .csv)")
            self.ent_planilha.pack(side="left", fill="x", expand=True)
            ctk.CTkButton(self.f_excel, text="Procurar…", width=90, fg_color=AZUL, command=self._escolher
                          ).pack(side="left", padx=(8, 0))
            self.f_totvs = ctk.CTkFrame(c1, fg_color="transparent")
            self.lbl_totvs = ctk.CTkLabel(self.f_totvs, text="", anchor="w", text_color="gray30")
            self.lbl_totvs.pack(side="left", fill="x", expand=True)
            self.f_excel.pack(fill="x", padx=16, pady=(0, 14))

            # 2. filtros
            c2 = Card(esq, "2  Filtros")
            c2.pack(fill="x", pady=(0, 10))
            f = ctk.CTkFrame(c2, fg_color="transparent")
            f.pack(fill="x", padx=16)
            ctk.CTkLabel(f, text="Grupos de estoque:").pack(side="left")
            self.ent_grupos = ctk.CTkEntry(f, width=170)
            self.ent_grupos.insert(0, self.cfg.get("grupos_estoque", "MPR"))
            self.ent_grupos.pack(side="left", padx=8)
            ctk.CTkLabel(f, text="(vazio = todos)", text_color="gray50").pack(side="left")
            self.chk_comprados = ctk.CTkCheckBox(c2, text="Somente itens comprados", fg_color=AZUL)
            if self.cfg.get("somente_comprados", True):
                self.chk_comprados.select()
            self.chk_comprados.pack(anchor="w", padx=16, pady=(8, 14))

            # 3. fontes
            c3 = Card(esq, "3  Bases consultadas")
            c3.pack(fill="x", pady=(0, 10))
            self.chk_fontes, self.lbl_fontes = {}, {}
            for chave, nome in [("mouser", "Mouser"), ("digikey", "DigiKey"), ("nexar", "Octopart (Nexar)"),
                                ("ti", "TI (fabricante)")]:
                f = ctk.CTkFrame(c3, fg_color="transparent")
                f.pack(fill="x", padx=16, pady=2)
                cb = ctk.CTkCheckBox(f, text=nome, fg_color=AZUL, width=170)
                cb.pack(side="left")
                lb = ctk.CTkLabel(f, text="")
                lb.pack(side="left")
                self.chk_fontes[chave], self.lbl_fontes[chave] = cb, lb
            f = ctk.CTkFrame(c3, fg_color="transparent")
            f.pack(fill="x", padx=16, pady=(8, 14))
            self.chk_demo = ctk.CTkCheckBox(f, text="Modo demonstração (dados simulados)", fg_color="#C55A11")
            self.chk_demo.pack(side="left")
            self.btn_testar = ctk.CTkButton(f, text="Testar conexões", width=120, height=28, fg_color=AZUL_CLARO,
                                            command=self.testar_conexoes)
            self.btn_testar.pack(side="right")
            self.atualizar_fontes()

            self.btn_iniciar = ctk.CTkButton(esq, text="▶   Iniciar verificação", height=48, fg_color="#2E7D32",
                                             hover_color="#1B5E20", font=ctk.CTkFont(size=16, weight="bold"),
                                             command=self.iniciar)
            self.btn_iniciar.pack(fill="x", pady=(6, 6))
            self.btn_cancelar = ctk.CTkButton(esq, text="Cancelar", height=34, fg_color="gray60",
                                              state="disabled", command=self.cancelar.set)
            self.btn_cancelar.pack(fill="x")

            # direita: indicadores
            ind = ctk.CTkFrame(dir_, fg_color="transparent")
            ind.pack(fill="x")
            self.ind = {}
            for chave, titulo, st in [("ativo", "Ativos", ATIVO), ("laranja", "NRND / EOL", NRND),
                                      ("obsoleto", "Obsoletos", OBSOLETO), ("cinza", "Não encontrados", NAO_ENCONTRADO)]:
                w = Indicador(ind, titulo, st)
                w.pack(side="left", fill="x", expand=True, padx=(0, 10) if chave != "cinza" else 0)
                self.ind[chave] = w

            cp = Card(dir_, "Andamento")
            cp.pack(fill="both", expand=True, pady=(12, 0))
            self.lbl_etapa = ctk.CTkLabel(cp, text="Pronto para iniciar.", anchor="w")
            self.lbl_etapa.pack(fill="x", padx=16)
            self.prog = ctk.CTkProgressBar(cp, progress_color=AZUL, height=14)
            self.prog.set(0)
            self.prog.pack(fill="x", padx=16, pady=(4, 10))
            self.txt = ctk.CTkTextbox(cp, fg_color="#FAFBFD", font=ctk.CTkFont(family="Consolas", size=12))
            self.txt.pack(fill="both", expand=True, padx=16)
            rod = ctk.CTkFrame(cp, fg_color="transparent")
            rod.pack(fill="x", padx=16, pady=12)
            self.btn_abrir = ctk.CTkButton(rod, text="📊  Abrir relatório", fg_color=AZUL, state="disabled",
                                           command=lambda: abrir_arquivo(self.ultimo_relatorio))
            self.btn_abrir.pack(side="left")
            ctk.CTkButton(rod, text="📁  Pasta de relatórios", fg_color="transparent", text_color=AZUL,
                          border_width=1, border_color=AZUL, hover_color="#E8EEF8",
                          command=self._abrir_pasta).pack(side="left", padx=10)
            self.log("Bem-vindo! Escolha a origem dos códigos e clique em Iniciar verificação.")

        # ---------------- ações ----------------
        def atualizar_fontes(self):
            for chave in ("mouser", "digikey", "nexar", "ti"):
                c = self.cfg[chave]
                ok = bool(c.get("api_key")) if chave == "mouser" else bool(c.get("client_id") and c.get("client_secret"))
                self.lbl_fontes[chave].configure(text="✓ configurada" if ok else "sem chave — ver Configurações",
                                                 text_color="#2E7D32" if ok else "gray50")
                cb = self.chk_fontes[chave]
                cb.configure(state="normal" if ok else "disabled")
                (cb.select() if ok and c.get("ativo", True) else cb.deselect())
            if self.cfg.get("modo_demonstracao"):
                self.chk_demo.select()
            url = self.cfg["totvs"].get("url_base") or "TOTVS não configurado — ver Configurações > TOTVS"
            self.lbl_totvs.configure(text=url)

        def mostrar_teste(self, chave, ok, msg):
            curto = "✓ conectada" if ok else "✗ " + msg.split(" — ")[0][:38]
            self.lbl_fontes[chave].configure(text=curto, text_color="#2E7D32" if ok else "#C00000")
            self.log(f"Teste {self.chk_fontes[chave].cget('text')}: {msg}")

        def testar_conexoes(self):
            chaves = [k for k, cb in self.chk_fontes.items() if cb.cget("state") == "normal"]
            if not chaves:
                self.log("Nenhuma fonte com chave cadastrada. Abra Configurações.")
                return
            self.btn_testar.configure(state="disabled")
            for k in chaves:
                self.lbl_fontes[k].configure(text="testando…", text_color="gray40")

            def rodar():
                for k in chaves:
                    ok, msg = testar_fonte(self.cfg, k)
                    self.after(0, lambda k=k, ok=ok, msg=msg: self.mostrar_teste(k, ok, msg))
                self.after(0, lambda: self.btn_testar.configure(state="normal"))
            threading.Thread(target=rodar, daemon=True).start()

        def _trocar_origem(self, valor):
            if valor.startswith("TOTVS"):
                self.f_excel.pack_forget()
                self.f_totvs.pack(fill="x", padx=16, pady=(0, 14))
            else:
                self.f_totvs.pack_forget()
                self.f_excel.pack(fill="x", padx=16, pady=(0, 14))

        def _escolher(self):
            from tkinter import filedialog
            p = filedialog.askopenfilename(title="Planilha de códigos",
                                           filetypes=[("Planilhas", "*.xls *.xlsx *.xlsm *.csv"), ("Todos", "*.*")])
            if p:
                self.ent_planilha.delete(0, "end")
                self.ent_planilha.insert(0, p)

        def _abrir_pasta(self):
            p = Path(self.cfg.get("pasta_saida") or C.pasta_relatorios_padrao())
            p.mkdir(parents=True, exist_ok=True)
            abrir_arquivo(str(p))

        def log(self, msg):
            self.txt.insert("end", f"{datetime.now():%H:%M:%S}  {msg}\n")
            self.txt.see("end")

        def iniciar(self):
            from tkinter import messagebox
            origem = "totvs" if self.origem.get().startswith("TOTVS") else "excel"
            planilha = self.ent_planilha.get().strip()
            if origem == "excel" and not Path(planilha).is_file():
                messagebox.showwarning("Planilha", "Selecione uma planilha válida.")
                return
            self.cfg["grupos_estoque"] = self.ent_grupos.get().strip()
            self.cfg["somente_comprados"] = bool(self.chk_comprados.get())
            self.cfg["modo_demonstracao"] = bool(self.chk_demo.get())
            for chave, cb in self.chk_fontes.items():
                if cb.cget("state") == "normal":
                    self.cfg[chave]["ativo"] = bool(cb.get())
            C.save(self.cfg)
            self.cancelar.clear()
            self.btn_iniciar.configure(state="disabled")
            self.btn_cancelar.configure(state="normal")
            self.btn_abrir.configure(state="disabled")
            for w in self.ind.values():
                w.valor.configure(text="–")
            self.prog.set(0)
            threading.Thread(target=self._trabalho, args=(origem, planilha), daemon=True).start()

        def _trabalho(self, origem, planilha):
            from vri_partstatus.engine import Cancelado, Verificador
            put = self.fila.put
            try:
                v = Verificador(self.cfg, log=lambda m: put(("log", m)),
                                progresso=lambda a, b, e: put(("prog", (a, b, e))), cancelar=self.cancelar)
                comps, nome = carregar_componentes(self.cfg, origem, planilha, lambda m: put(("log", m)))
                put(("fim", v.executar(comps, nome)))
            except Cancelado:
                put(("erro", "Verificação cancelada pelo usuário. O que já foi consultado ficou salvo no cache."))
            except Exception as e:
                put(("erro", str(e)))

        def _consumir_fila(self):
            try:
                while True:
                    tipo, dado = self.fila.get_nowait()
                    if tipo == "log":
                        self.log(dado)
                    elif tipo == "prog":
                        a, b, etapa = dado
                        self.prog.set(a / b if b else 0)
                        self.lbl_etapa.configure(text=f"{etapa}: {a:,} de {b:,}".replace(",", "."))
                    elif tipo == "fim":
                        self._concluir(dado)
                    elif tipo == "erro":
                        self.log("⚠ " + dado)
                        self.lbl_etapa.configure(text="Interrompido.")
                        self._liberar()
            except queue.Empty:
                pass
            self.after(150, self._consumir_fila)

        def _concluir(self, r):
            p = r["pns"]
            fmt = lambda n: f"{n:,}".replace(",", ".")
            self.ind["ativo"].valor.configure(text=fmt(p.get(ATIVO, 0)))
            self.ind["laranja"].valor.configure(text=fmt(p.get("NRND", 0) + p.get("EOL", 0) + p.get("DESCONHECIDO", 0)))
            self.ind["obsoleto"].valor.configure(text=fmt(p.get(OBSOLETO, 0)))
            self.ind["cinza"].valor.configure(text=fmt(p.get(NAO_ENCONTRADO, 0) + p.get("PENDENTE", 0)))
            self.prog.set(1)
            self.lbl_etapa.configure(text=f"Concluído em {r['duracao_min']} min — {fmt(r['total_pns'])} partnumbers.")
            self.ultimo_relatorio = r["arquivo"]
            self.btn_abrir.configure(state="normal")
            self._liberar()

        def _liberar(self):
            self.btn_iniciar.configure(state="normal")
            self.btn_cancelar.configure(state="disabled")

    App().mainloop()


def main():
    ap = argparse.ArgumentParser(description="VRI PartStatus")
    ap.add_argument("--auto", action="store_true", help="execução agendada, sem janela")
    ap.add_argument("--excel", help="planilha de entrada (modo automático)")
    ap.add_argument("--forcar", action="store_true", help="roda mesmo se o mês já foi concluído")
    args = ap.parse_args()
    if args.auto:
        sys.exit(modo_automatico(args))
    iniciar_interface()


if __name__ == "__main__":
    main()
