"""Tk controls for manually sending one request to the local demo."""
from http.client import HTTPException
import json

from cyberwatch.lab import HISTORY, LabSession
from cyberwatch.lab_round import DemoRound, parse_round_fields

BUTTONS = (
    ("sales", "GET · Vendas"),
    ("post", "POST · Venda fictícia"),
    ("invalid", "POST · Sem valor"),
    ("analytics", "GET · Indicadores"),
)


class LabPanel:
    def __init__(self, frame):
        import tkinter as tk
        from tkinter import ttk

        from cyberwatch.theme import AMBER, GREEN, HAIRLINE, MUTED, RED, SELECT, SURFACE, TEXT

        self.session = LabSession()
        self.green, self.amber, self.red, self.muted = GREEN, AMBER, RED, MUTED
        self.chart = None
        self.round = DemoRound(frame.after, frame.after_cancel, lambda: self.run("analytics"),
                               self.round_changed)
        frame.bind("<Destroy>", lambda event: self.close() if event.widget is frame else None)
        heading = ttk.Frame(frame)
        heading.pack(fill="x", pady=(0, 6))
        ttk.Label(heading, text="> Laboratório HTTP", style="LabTitle.TLabel").pack(side="left")
        ttk.Label(heading, text="MINHA SESSÃO · LOOPBACK", style="Meta.TLabel").pack(side="right")
        ttk.Label(frame, text="Cada botão envia uma requisição HTTP ao exemplo de vendas neste computador.",
                  wraplength=700).pack(anchor="w", pady=(0, 8))
        controls = ttk.Frame(frame)
        controls.pack(fill="x")
        self.buttons = {}
        for action, label in BUTTONS:
            button = ttk.Button(controls, text=label, command=lambda key=action: self.run(key))
            button.pack(side="left", padx=(0, 6))
            self.buttons[action] = button
        self.reset_button = ttk.Button(controls, text="Limpar sessão", command=self.reset)
        self.reset_button.pack(side="right", padx=(6, 0))
        automatic = ttk.Frame(frame)
        automatic.pack(fill="x", pady=(7, 0))
        self.count_label = ttk.Label(automatic, text="Quantidade (1–60)")
        self.count_label.pack(side="left")
        field_options = dict(width=6, font="TkFixedFont", bg=SURFACE, fg=TEXT,
                             insertbackground=GREEN, disabledbackground=SURFACE,
                             disabledforeground=TEXT, selectbackground=SELECT,
                             selectforeground=TEXT, highlightbackground=HAIRLINE,
                             highlightcolor=GREEN, highlightthickness=1,
                             relief="flat", bd=4, exportselection=False)
        self.count = tk.Entry(automatic, **field_options)
        self.count.insert(0, "50")
        self.count.pack(side="left", padx=(5, 12))
        self.duration_label = ttk.Label(automatic, text="Período (1–120 s)")
        self.duration_label.pack(side="left")
        self.duration = tk.Entry(automatic, **field_options)
        self.duration.insert(0, "60")
        self.duration.pack(side="left", padx=(5, 12))
        self.start_button = ttk.Button(automatic, text="Iniciar rodada", command=self.start_round)
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(automatic, text="Parar", state="disabled", command=self.round.stop)
        self.stop_button.pack(side="left", padx=7)
        status_row = ttk.Frame(frame)
        status_row.pack(fill="x", pady=(4, 0))
        self.round_limit = ttk.Label(status_row, text="Máximo: 1 consulta por segundo", style="Meta.TLabel")
        self.round_limit.pack(side="right")
        self.round_status = ttk.Label(status_row, text="Exemplo: 5 consultas em 10 segundos.",
                                      style="Meta.TLabel", wraplength=480)
        self.round_status.pack(side="left", fill="x", expand=True)
        for field in (self.count, self.duration):
            field.bind("<Return>", self.start_from_keyboard)
        self.status = ttk.Label(frame, style="Meta.TLabel")
        self.status.pack(anchor="w", pady=(8, 4))

        columns = (
            ("id", "#", 46), ("time", "UTC", 90), ("method", "Método", 87),
            ("route", "Rota", 140), ("status", "Status", 75), ("ms", "Latência (ms)", 110),
        )
        wrap = ttk.Frame(frame)
        wrap.pack(fill="both", expand=True, pady=(2, 6))
        self.table = ttk.Treeview(wrap, columns=[key for key, _, _ in columns],
                                  height=5, show="headings", selectmode="browse")
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        for key, title, width in columns:
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=42, anchor="w")
        self.table.tag_configure("ok", foreground=GREEN)
        self.table.tag_configure("client", foreground=AMBER)
        self.table.tag_configure("server", foreground=RED)
        scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.select)
        self.chart = tk.Canvas(frame, background=SURFACE, height=112, highlightthickness=0)
        self.chart.pack(fill="x", pady=(0, 6))
        self.chart.bind("<Configure>", self.redraw)
        self.response = ttk.Label(frame, style="Meta.TLabel", wraplength=690)
        self.response.pack(anchor="w", pady=(0, 3))
        ttk.Label(frame, text=f"Últimas {HISTORY} requisições da sessão. Os cenários simulados ficam na aba Tráfego HTTP.",
                  style="Meta.TLabel", wraplength=700).pack(anchor="w")
        self.refresh()

    def run(self, action):
        try:
            sample = self.session.request(action)
        except (OSError, HTTPException, ValueError, RuntimeError):
            self.status.configure(text="Não foi possível conectar à API de demonstração local.")
            return False
        self.refresh(sample.number)
        return 200 <= sample.status < 300

    def start_from_keyboard(self, _event):
        self.start_round()
        return "break"

    def start_round(self):
        try:
            self.round.start(*parse_round_fields(self.count.get(), self.duration.get()))
        except ValueError as error:
            self.round_status.configure(text=str(error), foreground=self.amber)

    def round_changed(self, current):
        phase = current.phase
        running = phase == "running"
        self.start_button.configure(state="disabled" if running else "normal")
        self.stop_button.configure(state="normal" if running else "disabled")
        for control in (self.count, self.duration, *self.buttons.values()):
            control.configure(state="disabled" if running else "normal")
        count = f"{current.sent}/{current.total}"
        wait = f"{current.gap / 1000:g}".replace(".", ",")
        self.round_status.configure(foreground=self.amber if phase == "failed" else self.muted, text={
            "idle": "Exemplo: 5 consultas em 10 segundos.",
            "running": (f"Rodada iniciada · primeira consulta em {wait} s · {count}"
                        if not current.sent else f"Enviando {count} · intervalo de {wait} s"),
            "complete": f"Rodada concluída · {count}",
            "stopped": f"Rodada interrompida · {count}",
            "failed": f"Rodada encerrada por erro · {count}",
        }[phase])

    def close(self):
        self.round.stop(notify=False)
        self.session.close()

    def reset(self):
        self.round.reset()
        self.session.reset()
        self.refresh()

    def refresh(self, selected=None):
        self.status.configure(text=(
            f"{self.session.total} envios  |  {self.session.client_errors} respostas 4xx  |  "
            f"{self.session.server_errors} respostas 5xx"
        ))
        self.table.delete(*self.table.get_children())
        for item in reversed(self.session.history):
            status = "server" if item.status >= 500 else "client" if item.status >= 400 else "ok"
            self.table.insert("", "end", iid=str(item.number), tags=(status,), values=(
                item.number, item.time_utc, item.method, item.route, item.status, f"{item.latency_ms:.2f}",
            ))
        if selected is not None:
            key = str(selected)
            self.table.selection_set(key)
            self.table.focus(key)
            self.table.see(key)
        self.select()
        self.redraw()

    def select(self, _event=None):
        keys = self.table.selection()
        item = next((x for x in self.session.history if str(x.number) in keys), None)
        reply = json.dumps(item.reply, ensure_ascii=False, sort_keys=True) if item else "Nenhum envio selecionado."
        self.response.configure(text="Resposta: " + reply if item else reply)

    def redraw(self, _event=None):
        if self.chart is None:
            return
        chart = self.chart
        chart.delete("all")
        rows = list(self.session.history)
        chart.create_text(11, 14, text="Latência por envio (ms)", fill=self.muted, anchor="w")
        if not rows:
            chart.create_text(11, 52, text="Faça uma requisição para ver o primeiro ponto.",
                              fill=self.muted, anchor="w")
            return
        left, right, bottom = 60, max(chart.winfo_width(), 220) - 24, 88
        height = 52
        high = max(1, max(r.latency_ms for r in rows))
        chart.create_line(left, bottom, right, bottom, fill="#36566c")
        chart.create_text(left - 8, bottom, text="0", anchor="e", fill=self.muted)
        chart.create_text(left - 8, bottom - height, text=f"{high:.1f}", anchor="e", fill=self.muted)
        coords = [(left + (right - left) * (i / (len(rows) - 1) if len(rows) > 1 else 0.5),
                   bottom - height * r.latency_ms / high) for i, r in enumerate(rows)]
        for i, ((x, y), row) in enumerate(zip(coords, rows)):
            if i:
                chart.create_line(*coords[i - 1], x, y, fill=self.green, width=2)
            color = self.red if row.status >= 500 else self.amber if row.status >= 400 else self.green
            chart.create_oval(x - 3, y - 3, x + 3, y + 3, fill=color, outline="")


def add_lab_tab(tabs):
    from tkinter import ttk

    frame = ttk.Frame(tabs, padding=10)
    tabs.add(frame, text="Laboratório HTTP")
    return LabPanel(frame)
