"""
Águas Viena — Configurador do Sistema IoT
==========================================
GUI standalone para configurar e controlar o dashboard.
Navegação por sidebar (sem abas/notebook) para evitar bugs de foco.
"""

import json
import os
import platform
import subprocess
import sys
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, scrolledtext

# ── Caminhos ────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "app_config.json"
MANAGE_PY = BASE_DIR / "manage.py"
REQUIREMENTS = BASE_DIR / "requirements.txt"

IS_WIN = platform.system() == "Windows"
VENV_DIR = BASE_DIR / "venv"
VENV_PYTHON = VENV_DIR / ("Scripts/python.exe" if IS_WIN else "bin/python")
VENV_PIP = VENV_DIR / ("Scripts/pip.exe" if IS_WIN else "bin/pip")

NO_WINDOW = subprocess.CREATE_NO_WINDOW if IS_WIN else 0

# ── Tema escuro ─────────────────────────────────────────────
BG       = "#1a2332"
BG_SIDE  = "#141c27"
BG_CARD  = "#1e2d3d"
BG_INPUT = "#0f1923"
FG       = "#e6edf3"
FG_DIM   = "#8b949e"
ACCENT   = "#58a6ff"
GREEN    = "#52b788"
RED      = "#ff6b6b"
BORDER   = "#2a3a4a"
CYAN     = "#64ffda"
SIDEBAR_SEL = "#243447"

FONT     = ("Segoe UI", 10)
FONT_B   = ("Segoe UI", 10, "bold")
FONT_H   = ("Segoe UI", 13, "bold")
FONT_SM  = ("Segoe UI", 9)
FONT_MON = ("Consolas", 10)


def _ts():
    return datetime.now().strftime("%H:%M:%S")


def _list_serial_ports():
    try:
        import serial.tools.list_ports
        return [p.device for p in serial.tools.list_ports.comports()]
    except Exception:
        pass
    if IS_WIN:
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM")
            ports, i = [], 0
            while True:
                try:
                    _, port, _ = winreg.EnumValue(key, i); ports.append(str(port)); i += 1
                except OSError:
                    break
            return ports
        except OSError:
            return []
    import glob
    return sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*"))


# ── Config I/O ──────────────────────────────────────────────
def _load_config():
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"django_port": 8000, "firebase_cred_path": "", "serial_port": "",
            "baud_rate": 115200, "data_prefix": "SENSOR_DATA:", "sensors": []}


def _save_config(data):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# ── Diálogo de Sensor ──────────────────────────────────────
class SensorDialog(tk.Toplevel):
    def __init__(self, parent, sensor=None):
        super().__init__(parent)
        self.result = None
        self.transient(parent)
        self.grab_set()
        self.focus_force()
        self.title("Editar Sensor" if sensor else "Novo Sensor")
        self.configure(bg=BG)
        self.resizable(False, False)
        self._build(sensor or {})
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        px = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        py = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"+{max(0,px)}+{max(0,py)}")
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda e: self._cancel())

    def _mkentry(self, parent, text, value=""):
        tk.Label(parent, text=text, bg=BG, fg=FG, font=FONT_SM, anchor="w").pack(fill="x", pady=(6,1))
        e = tk.Entry(parent, bg=BG_INPUT, fg=FG, insertbackground=FG, relief="flat",
                     font=FONT_MON, highlightthickness=1, highlightbackground=BORDER,
                     highlightcolor=ACCENT)
        e.pack(fill="x", ipady=4)
        e.insert(0, value)
        return e

    def _build(self, s):
        c = tk.Frame(self, bg=BG, padx=20, pady=15)
        c.pack(fill="both", expand=True)
        fields = [("ID (único, sem espaços):", "id"), ("Nome de exibição:", "name"),
                  ("Chave serial (ex: PH):", "key"), ("Documento Firebase:", "firebase_doc"),
                  ("Unidade (ex: pH, °C):", "unit"), ("Ícone (emoji):", "icon")]
        self._ents = {}
        for lbl, key in fields:
            self._ents[key] = self._mkentry(c, lbl, s.get(key, ""))

        # cor
        cf = tk.Frame(c, bg=BG); cf.pack(fill="x", pady=(8,2))
        tk.Label(cf, text="Cor:", bg=BG, fg=FG, font=FONT_SM).pack(side="left")
        self._color = s.get("color", "#64ffda")
        self._swatch = tk.Label(cf, text="   ", bg=self._color, width=4, relief="solid",
                                bd=1, cursor="hand2")
        self._swatch.pack(side="left", padx=8)
        self._swatch.bind("<Button-1>", self._pick)
        self._centry = tk.Entry(cf, bg=BG_INPUT, fg=FG, insertbackground=FG, relief="flat",
                                font=FONT_MON, width=9, highlightthickness=1,
                                highlightbackground=BORDER, highlightcolor=ACCENT)
        self._centry.pack(side="left", ipady=3)
        self._centry.insert(0, self._color)

        # faixas
        rf = tk.LabelFrame(c, text="Faixas de Alerta", bg=BG, fg=FG_DIM, font=FONT_SM,
                           padx=10, pady=8)
        rf.pack(fill="x", pady=(10,0))
        self._rng = {}
        for i, (lbl, key, dflt) in enumerate([
            ("Ideal mín:", "min_ideal", 0), ("Ideal máx:", "max_ideal", 100),
            ("Alerta mín:", "min_warning", 0), ("Alerta máx:", "max_warning", 100)]):
            r, col = divmod(i, 2)
            tk.Label(rf, text=lbl, bg=BG, fg=FG, font=FONT_SM).grid(row=r, column=col*2, sticky="w", padx=(0,4), pady=2)
            e = tk.Entry(rf, bg=BG_INPUT, fg=FG, insertbackground=FG, relief="flat",
                         font=FONT_MON, width=8, highlightthickness=1,
                         highlightbackground=BORDER, highlightcolor=ACCENT)
            e.grid(row=r, column=col*2+1, padx=(0,12), pady=2, ipady=2)
            e.insert(0, str(s.get(key, dflt)))
            self._rng[key] = e

        bf = tk.Frame(c, bg=BG); bf.pack(fill="x", pady=(15,0))
        tk.Button(bf, text="Cancelar", bg=BG_CARD, fg=FG, relief="flat", font=FONT,
                  cursor="hand2", padx=18, pady=5, command=self._cancel).pack(side="right")
        tk.Button(bf, text="Salvar", bg=ACCENT, fg="#000", relief="flat", font=FONT_B,
                  cursor="hand2", padx=18, pady=5, command=self._save).pack(side="right", padx=(0,8))

    def _pick(self, _=None):
        c = colorchooser.askcolor(initialcolor=self._color, title="Cor do sensor")[1]
        if c:
            self._color = c; self._swatch.configure(bg=c)
            self._centry.delete(0,"end"); self._centry.insert(0,c)

    def _save(self):
        sid = self._ents["id"].get().strip()
        if not sid:
            messagebox.showwarning("Obrigatório", "O ID é obrigatório.", parent=self); return
        if " " in sid:
            messagebox.showwarning("Inválido", "ID não pode ter espaços.", parent=self); return
        self.result = {
            "id": sid,
            "name": self._ents["name"].get().strip() or sid,
            "key": self._ents["key"].get().strip().upper() or sid.upper(),
            "firebase_doc": self._ents["firebase_doc"].get().strip() or f"sensor{sid.capitalize()}",
            "unit": self._ents["unit"].get().strip(),
            "icon": self._ents["icon"].get().strip() or "📊",
            "color": self._centry.get().strip() or "#64ffda",
        }
        for k, e in self._rng.items():
            try: self.result[k] = float(e.get())
            except ValueError: self.result[k] = 0.0
        self.destroy()

    def _cancel(self):
        self.result = None; self.destroy()


# ────────────────────────────────────────────────────────────
#  Aplicação Principal — navegação por sidebar (sem ttk.Notebook)
# ────────────────────────────────────────────────────────────
class App:
    PAGES = [
        ("srv", "Servidor",  "🖥️"),
        ("ser", "Serial",    "📡"),
        ("sen", "Sensores",  "📊"),
        ("adm", "Usuários",  "👤"),
    ]

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Águas Viena — Configurador")
        self.root.geometry("980x700")
        self.root.minsize(870, 620)
        self.root.configure(bg=BG)
        self.config = _load_config()
        self.server_proc = None
        self.bridge_proc = None
        self._current_page = None
        self._frames = {}
        self._nav_btns = {}
        self._build()
        self._populate()
        self._show_page("srv")
        self._check_env()

    # ============================================================
    #  Layout principal
    # ============================================================
    def _build(self):
        # ---- header ----
        hdr = tk.Frame(self.root, bg=BG_SIDE, height=48)
        hdr.pack(fill="x"); hdr.pack_propagate(False)
        tk.Label(hdr, text="💧  Águas Viena", bg=BG_SIDE, fg=CYAN, font=FONT_H).pack(side="left", padx=15)
        sf = tk.Frame(hdr, bg=BG_SIDE); sf.pack(side="right", padx=15)
        self._lbl_dj = tk.Label(sf, text="● Servidor parado", bg=BG_SIDE, fg=RED, font=FONT_SM)
        self._lbl_dj.pack(side="left", padx=(0,15))
        self._lbl_sr = tk.Label(sf, text="● Serial parado", bg=BG_SIDE, fg=RED, font=FONT_SM)
        self._lbl_sr.pack(side="left")

        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True)

        # ---- sidebar ----
        sidebar = tk.Frame(body, bg=BG_SIDE, width=170)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        tk.Frame(sidebar, bg=BG_SIDE, height=10).pack()

        for key, label, icon in self.PAGES:
            btn = tk.Button(
                sidebar, text=f"  {icon}  {label}", anchor="w", bg=BG_SIDE, fg=FG,
                activebackground=SIDEBAR_SEL, activeforeground=CYAN,
                relief="flat", font=FONT, cursor="hand2", padx=14, pady=10, bd=0,
                command=lambda k=key: self._show_page(k))
            btn.pack(fill="x")
            self._nav_btns[key] = btn

        tk.Frame(sidebar, bg=BORDER, height=1).pack(fill="x", pady=15, padx=10)
        tk.Button(sidebar, text="  💾  Salvar Config", anchor="w", bg=BG_SIDE, fg=GREEN,
                  activebackground=SIDEBAR_SEL, activeforeground=GREEN,
                  relief="flat", font=FONT_B, cursor="hand2", padx=14, pady=10, bd=0,
                  command=self._save_cfg).pack(fill="x")

        # ---- content area ----
        self._content = tk.Frame(body, bg=BG)
        self._content.pack(side="left", fill="both", expand=True)

        for key, _, _ in self.PAGES:
            f = tk.Frame(self._content, bg=BG)
            self._frames[key] = f
        self._build_srv(self._frames["srv"])
        self._build_ser(self._frames["ser"])
        self._build_sen(self._frames["sen"])
        self._build_adm(self._frames["adm"])

        # ---- log ----
        lf = tk.Frame(self.root, bg=BG_SIDE)
        lf.pack(fill="x", padx=0, pady=0)
        self._log = scrolledtext.ScrolledText(
            lf, height=7, bg=BG_INPUT, fg=FG, insertbackground=FG,
            font=("Consolas", 9), relief="flat", state="disabled",
            highlightthickness=0, bd=0)
        self._log.pack(fill="x", padx=0, pady=0)

    def _show_page(self, key):
        if self._current_page == key:
            return
        for k, f in self._frames.items():
            f.pack_forget()
        self._frames[key].pack(fill="both", expand=True, padx=20, pady=15)
        for k, btn in self._nav_btns.items():
            btn.configure(bg=SIDEBAR_SEL if k == key else BG_SIDE,
                          fg=CYAN if k == key else FG)
        self._current_page = key

    # ============================================================
    #  Helpers de UI
    # ============================================================
    def _card(self, parent, title):
        c = tk.LabelFrame(parent, text=f"  {title}  ", bg=BG_CARD, fg=CYAN, font=FONT_B,
                          padx=18, pady=12, relief="flat", bd=0,
                          highlightthickness=1, highlightbackground=BORDER)
        c.pack(fill="x", pady=(0, 12))
        return c

    def _field(self, parent, label, row, width=35, show=None):
        tk.Label(parent, text=label, bg=BG_CARD, fg=FG, font=FONT, anchor="w").grid(
            row=row, column=0, sticky="w", padx=(0,10), pady=5)
        kw = dict(bg=BG_INPUT, fg=FG, insertbackground=FG, relief="flat", font=FONT_MON,
                  width=width, highlightthickness=1, highlightbackground=BORDER,
                  highlightcolor=ACCENT)
        if show:
            kw["show"] = show
        e = tk.Entry(parent, **kw)
        e.grid(row=row, column=1, sticky="w", pady=5, ipady=3)
        return e

    def _btn(self, parent, text, color, fg, cmd, **kw):
        b = tk.Button(parent, text=text, bg=color, fg=fg, relief="flat", font=FONT_B,
                      cursor="hand2", padx=14, pady=7, activebackground=color, bd=0,
                      command=cmd, **kw)
        return b

    # ============================================================
    #  Página: Servidor
    # ============================================================
    def _build_srv(self, page):
        # -- Configuração --
        c = self._card(page, "Configuração")
        c.columnconfigure(1, weight=1)
        self._e_port = self._field(c, "Porta do servidor:", 0, width=8)
        tk.Label(c, text="Credencial Firebase:", bg=BG_CARD, fg=FG, font=FONT, anchor="w").grid(
            row=1, column=0, sticky="w", padx=(0,10), pady=5)
        ff = tk.Frame(c, bg=BG_CARD); ff.grid(row=1, column=1, sticky="ew", pady=5)
        self._e_fb = tk.Entry(ff, bg=BG_INPUT, fg=FG, insertbackground=FG, relief="flat",
                              font=FONT_MON, highlightthickness=1,
                              highlightbackground=BORDER, highlightcolor=ACCENT)
        self._e_fb.pack(side="left", fill="x", expand=True, ipady=3)
        tk.Button(ff, text=" 📁 ", bg=BG_CARD, fg=FG, relief="flat", font=FONT,
                  cursor="hand2", bd=0, command=self._browse_fb).pack(side="left", padx=(4,0))

        # -- Preparação --
        c2 = self._card(page, "Preparação (primeira vez)")
        row = tk.Frame(c2, bg=BG_CARD); row.pack(anchor="w")
        for txt, cmd in [("📦 Instalar Deps", self._install_deps),
                         ("🗃️ Migrações", self._migrate),
                         ("📁 Coletar Estáticos", self._collectstatic)]:
            self._btn(row, txt, BG_CARD, FG, cmd).pack(side="left", padx=(0,6))

        # -- Controle --
        c3 = self._card(page, "Controle do Servidor")
        row = tk.Frame(c3, bg=BG_CARD); row.pack(anchor="w")
        self._btn_dj_start = self._btn(row, "▶  Iniciar", GREEN, "#000", self._start_server)
        self._btn_dj_start.pack(side="left", padx=(0,6))
        self._btn_dj_stop = self._btn(row, "⏹  Parar", RED, "#fff", self._stop_server, state="disabled")
        self._btn_dj_stop.pack(side="left", padx=(0,6))
        self._btn(row, "🌐  Abrir no Navegador", BG_CARD, ACCENT, self._open_browser).pack(side="left")

    # ============================================================
    #  Página: Serial
    # ============================================================
    def _build_ser(self, page):
        c = self._card(page, "Comunicação Serial")
        c.columnconfigure(1, weight=1)
        tk.Label(c, text="Porta:", bg=BG_CARD, fg=FG, font=FONT, anchor="w").grid(
            row=0, column=0, sticky="w", padx=(0,10), pady=5)
        pf = tk.Frame(c, bg=BG_CARD); pf.grid(row=0, column=1, sticky="w", pady=5)
        self._var_port = tk.StringVar()
        self._om_port = tk.OptionMenu(pf, self._var_port, "")
        self._om_port.configure(bg=BG_INPUT, fg=FG, font=FONT_MON, relief="flat",
                                highlightthickness=1, highlightbackground=BORDER,
                                activebackground=BG_CARD, activeforeground=FG, bd=0, width=12)
        self._om_port["menu"].configure(bg=BG_INPUT, fg=FG, font=FONT_MON,
                                        activebackground=ACCENT, activeforeground="#000")
        self._om_port.pack(side="left")
        tk.Button(pf, text="🔄", bg=BG_CARD, fg=FG, relief="flat", font=FONT_SM,
                  cursor="hand2", bd=0, command=self._refresh_ports).pack(side="left", padx=(6,0))

        tk.Label(c, text="Baud Rate:", bg=BG_CARD, fg=FG, font=FONT, anchor="w").grid(
            row=1, column=0, sticky="w", padx=(0,10), pady=5)
        self._var_baud = tk.StringVar(value="115200")
        om_baud = tk.OptionMenu(c, self._var_baud, "9600","19200","38400","57600","115200","230400")
        om_baud.configure(bg=BG_INPUT, fg=FG, font=FONT_MON, relief="flat",
                          highlightthickness=1, highlightbackground=BORDER,
                          activebackground=BG_CARD, activeforeground=FG, bd=0, width=12)
        om_baud["menu"].configure(bg=BG_INPUT, fg=FG, font=FONT_MON,
                                  activebackground=ACCENT, activeforeground="#000")
        om_baud.grid(row=1, column=1, sticky="w", pady=5)

        self._e_prefix = self._field(c, "Prefixo dos dados:", 2)

        c2 = self._card(page, "Ponte Serial ↔ Firebase")
        row = tk.Frame(c2, bg=BG_CARD); row.pack(anchor="w")
        self._btn_br_start = self._btn(row, "▶  Iniciar Ponte", GREEN, "#000", self._start_bridge)
        self._btn_br_start.pack(side="left", padx=(0,6))
        self._btn_br_stop = self._btn(row, "⏹  Parar Ponte", RED, "#fff", self._stop_bridge, state="disabled")
        self._btn_br_stop.pack(side="left")

    # ============================================================
    #  Página: Sensores
    # ============================================================
    def _build_sen(self, page):
        c = self._card(page, "Sensores Configurados")

        # lista (Listbox simples, não Treeview — mais confiável)
        lf = tk.Frame(c, bg=BG_INPUT, highlightthickness=1, highlightbackground=BORDER)
        lf.pack(fill="both", expand=True, pady=(0,8))
        self._slist = tk.Listbox(lf, bg=BG_INPUT, fg=FG, font=("Segoe UI", 11),
                                 selectbackground=ACCENT, selectforeground="#000",
                                 relief="flat", bd=0, highlightthickness=0, activestyle="none")
        sb = tk.Scrollbar(lf, command=self._slist.yview)
        self._slist.configure(yscrollcommand=sb.set)
        self._slist.pack(side="left", fill="both", expand=True, padx=2, pady=2)
        sb.pack(side="right", fill="y")

        row = tk.Frame(c, bg=BG_CARD); row.pack(anchor="w")
        self._btn(row, "➕ Adicionar", GREEN, "#000", self._add_sensor).pack(side="left", padx=(0,6))
        self._btn(row, "✏️ Editar", ACCENT, "#000", self._edit_sensor).pack(side="left", padx=(0,6))
        self._btn(row, "🗑️ Remover", RED, "#fff", self._del_sensor).pack(side="left")

    # ============================================================
    #  Página: Usuários
    # ============================================================
    def _build_adm(self, page):
        c = self._card(page, "Criar Novo Usuário")
        c.columnconfigure(1, weight=1)
        self._e_user  = self._field(c, "Usuário:", 0, 22)
        self._e_email = self._field(c, "E-mail:",  1, 22)
        self._e_pass  = self._field(c, "Senha:",   2, 22, show="•")
        bf = tk.Frame(c, bg=BG_CARD); bf.grid(row=3, column=0, columnspan=2, sticky="w", pady=(8,0))
        self._btn(bf, "➕ Criar Usuário", GREEN, "#000", self._create_user).pack(side="left")

        c2 = self._card(page, "Alterar Senha")
        c2.columnconfigure(1, weight=1)
        self._e_chg_user = self._field(c2, "Usuário:",    0, 22)
        self._e_chg_pass = self._field(c2, "Nova Senha:", 1, 22, show="•")
        bf2 = tk.Frame(c2, bg=BG_CARD); bf2.grid(row=2, column=0, columnspan=2, sticky="w", pady=(8,0))
        self._btn(bf2, "🔑 Alterar Senha", ACCENT, "#000", self._change_password).pack(side="left")

    # ============================================================
    #  Populate
    # ============================================================
    def _populate(self):
        self._e_port.insert(0, str(self.config.get("django_port", 8000)))
        self._e_fb.insert(0, self.config.get("firebase_cred_path", ""))
        self._e_prefix.insert(0, self.config.get("data_prefix", "SENSOR_DATA:"))
        self._var_baud.set(str(self.config.get("baud_rate", 115200)))
        self._refresh_ports()
        sp = self.config.get("serial_port", "")
        if sp:
            self._var_port.set(sp)
        self._refresh_sensor_list()

    def _refresh_sensor_list(self):
        self._slist.delete(0, "end")
        for s in self.config.get("sensors", []):
            icon = s.get("icon", "📊")
            name = s.get("name", s["id"])
            unit = s.get("unit", "")
            key  = s.get("key", "")
            self._slist.insert("end", f"  {icon}  {name}  [{key}]  ({unit})")

    def _refresh_ports(self):
        menu = self._om_port["menu"]
        menu.delete(0, "end")
        ports = _list_serial_ports()
        for p in ports:
            menu.add_command(label=p, command=lambda v=p: self._var_port.set(v))
        if ports and not self._var_port.get():
            self._var_port.set(ports[0])

    def _check_env(self):
        if VENV_PYTHON.exists():
            self._log_msg("✅ Ambiente virtual detectado.")
        else:
            self._log_msg("⚠ Venv não encontrado — clique em 'Instalar Deps'.")
        cred = self.config.get("firebase_cred_path", "")
        if cred and Path(cred).exists():
            self._log_msg("✅ Credencial Firebase encontrada.")
        else:
            self._log_msg("⚠ Configure a credencial Firebase na aba Servidor.")
        n = len(self.config.get("sensors", []))
        self._log_msg(f"📊 {n} sensor(es) configurado(s).")

    # ============================================================
    #  Log
    # ============================================================
    def _log_msg(self, msg):
        def _w():
            self._log.configure(state="normal")
            self._log.insert("end", f"[{_ts()}] {msg}\n")
            self._log.see("end")
            self._log.configure(state="disabled")
        self.root.after(0, _w)

    # ============================================================
    #  Config persistence
    # ============================================================
    def _save_cfg(self):
        try: self.config["django_port"] = int(self._e_port.get() or 8000)
        except ValueError: self.config["django_port"] = 8000
        self.config["firebase_cred_path"] = self._e_fb.get().strip()
        self.config["serial_port"] = self._var_port.get().strip()
        try: self.config["baud_rate"] = int(self._var_baud.get() or 115200)
        except ValueError: self.config["baud_rate"] = 115200
        self.config["data_prefix"] = self._e_prefix.get().strip() or "SENSOR_DATA:"
        _save_config(self.config)
        self._log_msg("💾 Configuração salva com sucesso!")

    # ============================================================
    #  Subprocess helpers
    # ============================================================
    def _py(self):
        if VENV_PYTHON.exists(): return str(VENV_PYTHON)
        self._log_msg("⚠ Usando Python do sistema (venv ausente).")
        return sys.executable

    def _run_bg(self, args, done_msg=None, on_done=None):
        def _w():
            try:
                proc = subprocess.Popen(
                    args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, cwd=str(BASE_DIR), creationflags=NO_WINDOW)
                for line in proc.stdout:
                    self._log_msg(line.rstrip())
                proc.wait()
                if proc.returncode == 0:
                    self._log_msg(done_msg or "✅ Concluído.")
                else:
                    self._log_msg(f"❌ Código de saída {proc.returncode}.")
                if on_done:
                    self.root.after(0, on_done)
            except Exception as exc:
                self._log_msg(f"❌ Erro: {exc}")
        threading.Thread(target=_w, daemon=True).start()

    # ============================================================
    #  Server
    # ============================================================
    def _browse_fb(self):
        p = filedialog.askopenfilename(title="Credencial Firebase",
                                       filetypes=[("JSON", "*.json"), ("Todos", "*.*")])
        if p:
            self._e_fb.delete(0, "end"); self._e_fb.insert(0, p)

    def _install_deps(self):
        self._save_cfg()
        if not VENV_DIR.exists():
            self._log_msg("📦 Criando venv...")
            try:
                subprocess.run([sys.executable, "-m", "venv", str(VENV_DIR)],
                               check=True, cwd=str(BASE_DIR), creationflags=NO_WINDOW)
                self._log_msg("✅ Venv criado.")
            except subprocess.CalledProcessError as e:
                self._log_msg(f"❌ Falha: {e}"); return
        pip = str(VENV_PIP) if VENV_PIP.exists() else self._py()
        extra = [] if VENV_PIP.exists() else ["-m", "pip"]
        self._log_msg("📦 Instalando dependências...")
        self._run_bg([pip, *extra, "install", "-r", str(REQUIREMENTS)],
                     "✅ Dependências instaladas!")

    def _migrate(self):
        self._save_cfg()
        self._log_msg("🗃 Aplicando migrações...")
        self._run_bg([self._py(), str(MANAGE_PY), "migrate"], "✅ Migrações aplicadas!")

    def _collectstatic(self):
        self._log_msg("📁 Coletando estáticos...")
        self._run_bg([self._py(), str(MANAGE_PY), "collectstatic", "--noinput"],
                     "✅ Estáticos coletados!")

    def _start_server(self):
        self._save_cfg()
        port = self.config.get("django_port", 8000)
        self._log_msg(f"▶ Iniciando servidor na porta {port}...")
        try:
            self.server_proc = subprocess.Popen(
                [self._py(), str(MANAGE_PY), "runserver", f"0.0.0.0:{port}"],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, cwd=str(BASE_DIR), creationflags=NO_WINDOW)
        except Exception as exc:
            self._log_msg(f"❌ {exc}"); return
        self._btn_dj_start.configure(state="disabled")
        self._btn_dj_stop.configure(state="normal")
        self._lbl_dj.configure(text=f"● Servidor: porta {port}", fg=GREEN)
        self._log_msg(f"✅ Servidor rodando — http://localhost:{port}")
        def _r():
            try:
                for line in self.server_proc.stdout:
                    self._log_msg(f"[Django] {line.rstrip()}")
            except Exception: pass
            self.root.after(0, self._on_dj_stop)
        threading.Thread(target=_r, daemon=True).start()

    def _stop_server(self):
        if self.server_proc:
            self.server_proc.terminate()
            try: self.server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired: self.server_proc.kill()
            self.server_proc = None
        self._on_dj_stop()
        self._log_msg("⏹ Servidor parado.")

    def _on_dj_stop(self):
        self._btn_dj_start.configure(state="normal")
        self._btn_dj_stop.configure(state="disabled")
        self._lbl_dj.configure(text="● Servidor parado", fg=RED)

    def _open_browser(self):
        import webbrowser
        webbrowser.open(f"http://localhost:{self.config.get('django_port',8000)}")

    # ============================================================
    #  Serial
    # ============================================================
    def _start_bridge(self):
        self._save_cfg()
        port = self._var_port.get().strip()
        if not port:
            messagebox.showwarning("Serial", "Selecione uma porta serial."); return
        baud = self._var_baud.get()
        self._log_msg(f"📡 Iniciando ponte {port} @ {baud}...")
        try:
            self.bridge_proc = subprocess.Popen(
                [self._py(), str(MANAGE_PY), "serial_bridge", "--port", port, "--baud", baud],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, cwd=str(BASE_DIR), creationflags=NO_WINDOW)
        except Exception as exc:
            self._log_msg(f"❌ {exc}"); return
        self._btn_br_start.configure(state="disabled")
        self._btn_br_stop.configure(state="normal")
        self._lbl_sr.configure(text=f"● Serial: {port}", fg=GREEN)
        self._log_msg(f"✅ Ponte serial ativa em {port}!")
        def _r():
            try:
                for line in self.bridge_proc.stdout:
                    self._log_msg(f"[Serial] {line.rstrip()}")
            except Exception: pass
            self.root.after(0, self._on_br_stop)
        threading.Thread(target=_r, daemon=True).start()

    def _stop_bridge(self):
        if self.bridge_proc:
            self.bridge_proc.terminate()
            try: self.bridge_proc.wait(timeout=5)
            except subprocess.TimeoutExpired: self.bridge_proc.kill()
            self.bridge_proc = None
        self._on_br_stop()
        self._log_msg("⏹ Ponte serial parada.")

    def _on_br_stop(self):
        self._btn_br_start.configure(state="normal")
        self._btn_br_stop.configure(state="disabled")
        self._lbl_sr.configure(text="● Serial parado", fg=RED)

    # ============================================================
    #  Sensor CRUD
    # ============================================================
    def _sel_sensor(self):
        sel = self._slist.curselection()
        if not sel:
            return None, None
        idx = sel[0]
        sensors = self.config.get("sensors", [])
        if idx < len(sensors):
            return idx, sensors[idx]
        return None, None

    def _add_sensor(self):
        dlg = SensorDialog(self.root)
        self.root.wait_window(dlg)
        if not dlg.result:
            return
        ids = {s["id"] for s in self.config.get("sensors", [])}
        if dlg.result["id"] in ids:
            messagebox.showwarning("Duplicado", f"Já existe sensor com ID '{dlg.result['id']}'.")
            return
        self.config.setdefault("sensors", []).append(dlg.result)
        self._save_cfg()
        self._refresh_sensor_list()
        self._log_msg(f"➕ Sensor '{dlg.result['name']}' adicionado.")

    def _edit_sensor(self):
        idx, sensor = self._sel_sensor()
        if sensor is None:
            messagebox.showinfo("Seleção", "Selecione um sensor para editar."); return
        dlg = SensorDialog(self.root, sensor=sensor)
        self.root.wait_window(dlg)
        if dlg.result:
            dlg.result["id"] = sensor["id"]
            self.config["sensors"][idx] = dlg.result
            self._save_cfg()
            self._refresh_sensor_list()
            self._log_msg(f"✏ Sensor '{dlg.result['name']}' atualizado.")

    def _del_sensor(self):
        idx, sensor = self._sel_sensor()
        if sensor is None:
            messagebox.showinfo("Seleção", "Selecione um sensor."); return
        name = sensor.get("name", sensor["id"])
        if messagebox.askyesno("Confirmar", f"Remover '{name}'?"):
            self.config["sensors"].pop(idx)
            self._save_cfg()
            self._refresh_sensor_list()
            self._log_msg(f"🗑 Sensor '{name}' removido.")

    # ============================================================
    #  Admin
    # ============================================================
    def _create_user(self):
        user = self._e_user.get().strip()
        email = self._e_email.get().strip()
        pw = self._e_pass.get()
        if not user or not pw:
            messagebox.showwarning("Obrigatório", "Usuário e senha são obrigatórios."); return
        self._log_msg(f"👤 Criando '{user}'...")
        env = os.environ.copy()
        env["DJANGO_SUPERUSER_USERNAME"] = user
        env["DJANGO_SUPERUSER_EMAIL"] = email or f"{user}@local"
        env["DJANGO_SUPERUSER_PASSWORD"] = pw
        def _w():
            try:
                p = subprocess.Popen(
                    [self._py(), str(MANAGE_PY), "createsuperuser", "--noinput"],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, cwd=str(BASE_DIR), env=env, creationflags=NO_WINDOW)
                out = p.communicate()[0]
                for l in out.splitlines(): self._log_msg(l)
                self._log_msg(f"✅ Usuário '{user}' criado!" if p.returncode == 0
                              else f"⚠ Verifique se já existe (código {p.returncode}).")
            except Exception as e: self._log_msg(f"❌ {e}")
        threading.Thread(target=_w, daemon=True).start()

    def _change_password(self):
        user = self._e_chg_user.get().strip()
        pw = self._e_chg_pass.get()
        if not user or not pw:
            messagebox.showwarning("Obrigatório", "Usuário e nova senha são obrigatórios."); return
        self._log_msg(f"🔑 Alterando senha de '{user}'...")
        def _w():
            try:
                p = subprocess.Popen(
                    [self._py(), str(MANAGE_PY), "changepassword", user],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, text=True, cwd=str(BASE_DIR),
                    creationflags=NO_WINDOW)
                out = p.communicate(input=f"{pw}\n{pw}\n")[0]
                for l in out.splitlines(): self._log_msg(l)
                self._log_msg(f"✅ Senha alterada!" if p.returncode == 0
                              else f"❌ Falha (código {p.returncode}).")
            except Exception as e: self._log_msg(f"❌ {e}")
        threading.Thread(target=_w, daemon=True).start()

    # ============================================================
    #  Lifecycle
    # ============================================================
    def _on_close(self):
        if self.server_proc or self.bridge_proc:
            if not messagebox.askyesno("Sair", "Há processos rodando. Parar tudo e sair?"):
                return
        if self.server_proc: self.server_proc.terminate()
        if self.bridge_proc: self.bridge_proc.terminate()
        self._save_cfg()
        self.root.destroy()

    def run(self):
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.mainloop()


# ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    os.chdir(BASE_DIR)
    App().run()
