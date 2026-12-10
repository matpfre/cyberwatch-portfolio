"""Local Tk view for the bundled, synthetic HTTP experiment."""
from datetime import datetime
from importlib.resources import as_file, files
from pathlib import Path
import sqlite3

from cyberwatch.http_metrics import analyze, read_windows
from cyberwatch.ingest import InputError
from cyberwatch.http_report import build_http_report, write_http_report
from cyberwatch.http_review import evidence_id, load_http_reviews, save_http_review
from cyberwatch.review import MAX_NOTE, STATUSES

STATUS = {
    "normal": "Normal",
    "pico_sem_degradacao": "Pico sem degradação",
    "alerta_sobrecarga": "Alerta de sobrecarga",
    "degradacao_sem_pico": "Degradação sem pico",
    "baseline_insuficiente": "Histórico insuficiente",
}
SIGNALS = {
    "volume_elevado": "volume elevado",
    "taxa_5xx_elevada": "taxa de erros 5xx elevada",
    "p95_elevado": "latência p95 elevada",
}
SERIES = (
    ("requests", "Volume", "req/min", "#55d9b6"),
    ("p95_ms", "Latência p95", "ms", "#86b9ff"),
    ("error_percent", "Erros 5xx", "%", "#f9c77e"),
)


def read_demo(directory: Path | None = None) -> list[dict]:
    """Read the bundled fictitious data, or an explicit local sample directory."""
    if directory is not None:
        return analyze(read_windows(directory / "http-baseline.jsonl", "baseline"),
                       read_windows(directory / "http-demo.jsonl", "observations"))

    samples = files("cyberwatch").joinpath("data")
    with (as_file(samples.joinpath("http-baseline.jsonl")) as baseline,
          as_file(samples.joinpath("http-demo.jsonl")) as observations):
        return analyze(read_windows(baseline, "baseline"),
                       read_windows(observations, "observations"))


def by_route(rows: list[dict]) -> dict[str, list[dict]]:
    routes = {}
    for row in sorted(rows, key=lambda row: row["start_utc"]):
        routes.setdefault(f'{row["method"]} {row["route"]}', []).append(row)
    return routes


def number(value):
    return "n/d" if value is None else f"{value:g}".replace(".", ",")


def window_details(row: dict) -> tuple[str, str]:
    rate = number(row["error_percent"])
    errors = "n/d" if rate == "n/d" else rate + "%"
    latency = f'{number(row["p95_ms"])} ms' if row["requests"] else "n/d"
    metrics = (f'{row["start_utc"][11:16]} UTC  |  {STATUS[row["status"]]}  |  '
               f'{row["requests"]} requisições  ·  {errors} de erros 5xx  ·  p95 {latency}')
    signals = ", ".join(SIGNALS[signal] for signal in row["sinais"])
    return metrics, ("Sinais: " + signals if signals else "Nenhum limiar atingido."
                     if row["status"] == "normal" else "Sem referência suficiente para classificar.")


def time_offsets(rows: list[dict]) -> list[float]:
    stamp = [datetime.fromisoformat(row["start_utc"]) for row in rows]
    return [(value - stamp[0]).total_seconds() / 60 for value in stamp]


def draw_charts(canvas, rows: list[dict], selected: int) -> list[float]:
    """Paint three scales against one UTC axis, returning clickable x positions."""
    canvas.delete("all")
    if not rows:
        return []
    width, height = max(canvas.winfo_width(), 470), max(canvas.winfo_height(), 250)
    left, right, upper = 125, width - 28, 9
    band_height = (height - upper - 31) / 3
    offsets = time_offsets(rows)
    xs = [left + (right - left) * (t / offsets[-1] if offsets[-1] else 0.5) for t in offsets]
    ink, faint, grid, highlight = "#e8f0f9", "#acc3db", "#31465c", "#ff9d9b"
    canvas.create_line(xs[selected], upper + 13, xs[selected], height - 31,
                       fill="#64798f", dash=(2, 3))

    for band, (key, title, unit, color) in enumerate(SERIES):
        top = upper + band_height * band
        y0, y1 = top + band_height - 11, top + 17
        vals = [None if key == "p95_ms" and not row["requests"] else row[key] for row in rows]
        baseline = rows[0]["baseline_requests_median"] if key == "requests" else None
        high = max([1, baseline or 0, *(v for v in vals if v is not None)])
        scale = high * 1.13

        def y(value):
            return y0 - (y0 - y1) * value / scale

        canvas.create_text(13, top + 16, anchor="w", text=title, fill=ink,
                           font=("TkDefaultFont", 10, "bold"))
        canvas.create_text(13, top + 34, anchor="w", text=unit, fill=faint)
        for mark in (0, high):
            canvas.create_line(left, y(mark), right, y(mark), fill=grid)
            canvas.create_text(left - 9, y(mark), text=number(mark), anchor="e", fill=faint)
        if baseline is not None:
            canvas.create_line(left, y(baseline), right, y(baseline), fill="#aabed1", dash=(5, 4))

        for i, value in enumerate(vals):
            if value is None:
                continue
            x, v = xs[i], y(value)
            if i and vals[i - 1] is not None and offsets[i] - offsets[i - 1] == 1:
                canvas.create_line(xs[i - 1], y(vals[i - 1]), x, v, fill=color, width=2)
            alert = rows[i]["status"] == "alerta_sobrecarga"
            radius = 6 if i == selected else 4
            if alert:
                canvas.create_polygon(x, v - radius - 1, x + radius + 1, v, x, v + radius + 1,
                                      x - radius - 1, v, fill=highlight, outline=ink if i == selected else "")
            else:
                canvas.create_oval(x - radius, v - radius, x + radius, v + radius,
                                   fill=color, outline=ink if i == selected else "")
    ticks = range(len(rows)) if len(rows) < 7 else (0, len(rows)//4, len(rows)//2, 3*len(rows)//4, len(rows)-1)
    last = -100
    for i in ticks:
        if xs[i] - last < 49:
            continue
        canvas.create_text(xs[i], height - 15, text=rows[i]["start_utc"][11:16], fill=faint)
        last = xs[i]
    return xs


class HTTPPanel:
    def __init__(self, frame, rows: list[dict], database: Path):
        import tkinter as tk
        from tkinter import ttk

        self.routes, self.rows, self.positions = by_route(rows), [], []
        self.database, self.review_key = database, None
        try:
            self.reviews = load_http_reviews(database)
            self.review_error = ""
        except (OSError, sqlite3.Error):
            self.reviews = {}
            self.review_error = "Não foi possível carregar as revisões HTTP do SQLite."
        heading = ttk.Frame(frame)
        heading.pack(fill="x", pady=(0, 7))
        ttk.Label(heading, text="Tráfego HTTP", font=("TkDefaultFont", 14, "bold")).pack(side="left")
        ttk.Label(heading, text="MODO DEMO · DADOS FICTÍCIOS").pack(side="right")
        if not self.routes:
            ttk.Label(frame, text="Amostra HTTP indisponível. Confira se a instalação do CyberWatch está completa.",
                      wraplength=550).pack(anchor="w")
            return
        controls = ttk.Frame(frame)
        controls.pack(fill="x")
        ttk.Label(controls, text="Rota").pack(side="left")
        self.route = ttk.Combobox(controls, state="readonly", width=19, values=sorted(self.routes))
        self.route.pack(side="left", padx=(6, 16))
        ttk.Label(controls, text="Janela (UTC)").pack(side="left")
        self.minute = ttk.Combobox(controls, state="readonly", width=24)
        self.minute.pack(side="left", padx=6)
        self.chart = tk.Canvas(frame, background="#142637", borderwidth=0, highlightthickness=0, height=280)
        self.chart.pack(fill="both", expand=True, pady=(7, 4))
        self.current = ttk.Label(frame, text="")
        self.current.pack(anchor="w")
        self.evidence = ttk.Label(frame, text="")
        self.evidence.pack(anchor="w", pady=(2, 0))
        ttk.Label(frame, text="Tracejado: volume de referência  ·  Losango: alerta  ·  Clique no gráfico ou use Janela.").pack(
            anchor="w", pady=(4, 0),
        )
        self.previous = ttk.Label(frame, text="")
        self.previous.pack(anchor="w", pady=(4, 2))
        review = ttk.LabelFrame(frame, text="Triagem manual · alertas HTTP", padding=(7, 4))
        review.pack(fill="x", pady=(3, 0))
        self.classification = ttk.Combobox(review, values=list(STATUSES.values()), width=14, state="disabled")
        self.classification.grid(row=0, column=0, sticky="w")
        from cyberwatch.theme import GREEN, HAIRLINE, MUTED, SELECT, SURFACE, TEXT

        self.note = tk.StringVar(frame)
        self.note_entry = tk.Entry(review, textvariable=self.note, state="disabled",
                                   fg=TEXT, bg=SURFACE, insertbackground=GREEN,
                                   disabledforeground=MUTED, disabledbackground=SURFACE,
                                   selectforeground=TEXT, selectbackground=SELECT,
                                   highlightthickness=1, highlightbackground=HAIRLINE,
                                   highlightcolor=GREEN, relief="flat", bd=4)
        self.note_entry.grid(row=0, column=1, sticky="ew", padx=7)
        review.columnconfigure(1, weight=1)
        self.save_button = ttk.Button(review, text="Salvar nota", state="disabled", command=self.save_review)
        self.save_button.grid(row=0, column=2)
        self.export_button = ttk.Button(review, text="Exportar relatório", state="disabled",
                                        command=self.export_report)
        self.export_button.grid(row=0, column=3, padx=(6, 0))
        self.review_status = ttk.Label(review, text=self.review_error or "Selecione um alerta para revisar.",
                                       style="Meta.TLabel", wraplength=650)
        self.review_status.grid(row=1, column=0, columnspan=4, sticky="w", pady=(3, 0))
        self.route.bind("<<ComboboxSelected>>", self.switch_route)
        self.minute.bind("<<ComboboxSelected>>", self.redraw)
        self.chart.bind("<Configure>", self.redraw)
        self.chart.bind("<Button-1>", self.select_point)
        self.route.set("GET /analytics" if "GET /analytics" in self.routes else sorted(self.routes)[0])
        self.switch_route()

    def switch_route(self, _event=None):
        self.rows = self.routes[self.route.get()]
        self.minute.configure(values=[row["start_utc"].replace("T", " ").removesuffix("Z") for row in self.rows])
        self.minute.current(0)
        self.redraw()

    def redraw(self, _event=None):
        if not self.rows:
            return
        selected = max(0, self.minute.current())
        self.positions = draw_charts(self.chart, self.rows, selected)
        title, detail = window_details(self.rows[selected])
        reference = self.rows[selected]["baseline_requests_median"]
        self.current.configure(text=title)
        self.evidence.configure(text=f"Referência: {number(reference)} req/min. {detail}")
        prior = window_details(self.rows[selected - 1])[0] if selected else None
        self.previous.configure(text=f"Janela anterior: {prior}" if prior else "Sem janela anterior nesta rota.")
        row = self.rows[selected]
        key = evidence_id(row)
        if key != self.review_key:
            self.review_key = key
            self.load_selection(key)

    def load_selection(self, key):
        enabled = key is not None and not self.review_error
        self.classification.configure(state="readonly" if enabled else "disabled")
        self.note_entry.configure(state="normal" if enabled else "disabled")
        self.save_button.configure(state="normal" if enabled else "disabled")
        stored = self.reviews.get(key)
        self.export_button.configure(state="normal" if enabled and stored else "disabled")
        self.classification.set(STATUSES[stored[0]] if stored else STATUSES["revisado"] if enabled else "")
        self.note.set(stored[1] if stored else "")
        self.review_status.configure(text=self.review_error or (
            f"{STATUSES[stored[0]]} · salva em {stored[2][11:19]} UTC" if stored else
            f"Nota fictícia obrigatória (1–{MAX_NOTE} caracteres). Alerta não identifica a causa." if enabled else
            "Selecione um alerta para revisar."
        ))

    def save_review(self):
        if self.review_key is None or self.review_error:
            return
        status = next((k for k, label in STATUSES.items() if label == self.classification.get()), "")
        try:
            row = self.rows[self.minute.current()]
            self.reviews[self.review_key] = save_http_review(self.database, row, status, self.note.get())
        except ValueError:
            self.review_status.configure(text=f"Escolha uma classificação e escreva de 1 a {MAX_NOTE} caracteres.")
            return
        except (OSError, sqlite3.Error):
            self.review_status.configure(text="Não foi possível salvar no SQLite. Sua nota continua no campo.")
            return
        self.load_selection(self.review_key)

    def export_report(self):
        from tkinter import filedialog

        stored = self.reviews.get(self.review_key)
        if not stored:
            return
        if self.note.get().strip() != stored[1] or self.classification.get() != STATUSES[stored[0]]:
            self.review_status.configure(text="Salve as alterações da triagem antes de exportar.")
            return
        selected = self.minute.current()
        row = self.rows[selected]
        previous = self.rows[selected - 1] if selected else None
        name = "cyberwatch-http-" + row["start_utc"].replace(":", "-") + ".md"
        target = filedialog.asksaveasfilename(
            parent=self.chart.winfo_toplevel(), title="Salvar relatório Markdown",
            initialfile=name, defaultextension=".md", filetypes=[("Markdown", "*.md")],
            confirmoverwrite=False,
        )
        if not target:
            return
        path = Path(target)
        if path.suffix.lower() != ".md":
            self.review_status.configure(text="Use a extensão .md para o relatório.")
            return
        try:
            write_http_report(path, build_http_report(row, previous, stored))
        except FileExistsError:
            self.review_status.configure(text="Esse arquivo já existe. Escolha outro nome para exportar.")
            return
        except (ValueError, OSError):
            self.review_status.configure(text="Não foi possível salvar o relatório.")
            return
        self.review_status.configure(text="Relatório Markdown salvo.")

    def select_point(self, event):
        if not self.positions:
            return
        selected = min(range(len(self.positions)), key=lambda idx: abs(event.x - self.positions[idx]))
        self.minute.current(selected)
        self.redraw()


def add_http_tab(tabs, database: Path):
    from tkinter import ttk

    frame = ttk.Frame(tabs, padding=10)
    tabs.add(frame, text="Tráfego HTTP")
    try:
        rows = read_demo()
    except (InputError, OSError):
        rows = []
    return HTTPPanel(frame, rows, database)
