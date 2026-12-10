"""Tkinter tab for the local incident workflow."""
from datetime import UTC, datetime
from pathlib import Path
import sqlite3

from cyberwatch.incident_metrics import first_triage_times, summarize
from cyberwatch.incidents import (
    MAX_NOTE, NEXT, PRIORITIES, STATES, advance_incident, history, list_incidents,
    open_incident, sla,
)
from cyberwatch.soc_case import timeline


class IncidentPanel:
    def __init__(self, tabs, database: Path):
        import tkinter as tk
        from tkinter import ttk

        self.database = database
        self.current = {}
        self.pending_key = None
        self.frame = ttk.Frame(tabs, padding=10)
        tabs.add(self.frame, text="Fila de incidentes")
        self.message = tk.StringVar(self.frame)
        self.summary = tk.StringVar(self.frame)
        self.metrics = tk.StringVar(self.frame)
        self.origin = tk.StringVar(self.frame, value="Selecione um alerta na aba Alertas e revisão.")
        self.priority = tk.StringVar(self.frame, value="P2")
        self.status = tk.StringVar(self.frame)
        self.note = tk.StringVar(self.frame)
        self.create_note = tk.StringVar(self.frame)

        ttk.Label(self.frame, textvariable=self.origin).pack(anchor="w")
        create = ttk.Frame(self.frame)
        create.pack(fill="x", pady=5)
        ttk.Label(create, text="Prioridade").pack(side="left")
        ttk.Combobox(create, values=list(PRIORITIES), textvariable=self.priority,
                     state="readonly", width=4).pack(side="left", padx=5)
        ttk.Label(create, text="Motivo de abertura").pack(side="left")
        ttk.Entry(create, textvariable=self.create_note).pack(side="left", fill="x", expand=True, padx=5)
        self.create_button = ttk.Button(
            create, text="Abrir chamado", command=self.create, state="disabled",
        )
        self.create_button.pack(side="left")
        ttk.Label(self.frame, text="SLA do laboratório: P1 = 1 h, P2 = 4 h, P3 = 24 h.").pack(anchor="w")
        headline = ttk.Frame(self.frame)
        headline.pack(fill="x", pady=5)
        ttk.Label(headline, textvariable=self.summary).pack(side="left")
        self.case_button = ttk.Button(headline, text="Ver linha do tempo", command=self.show_case,
                                      state="disabled")
        self.case_button.pack(side="right")
        ttk.Label(self.frame, textvariable=self.metrics, wraplength=710).pack(anchor="w", pady=(0, 5))

        listbox = ttk.Frame(self.frame)
        listbox.pack(fill="both", expand=True)
        cols = ("id", "alerta", "prioridade", "status", "prazo", "sla")
        self.tree = ttk.Treeview(listbox, columns=cols, show="headings", height=5, selectmode="browse")
        for col, title, size in zip(
            cols, ("Chamado", "Alerta", "Prioridade", "Status", "Prazo (UTC)", "SLA"),
            (60, 100, 70, 95, 160, 145), strict=True,
        ):
            self.tree.heading(col, text=title)
            self.tree.column(col, width=size, minwidth=42)
        scroll = ttk.Scrollbar(listbox, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.selected)

        form = ttk.Frame(self.frame)
        form.pack(fill="x", pady=5)
        ttk.Label(form, text="Novo status").pack(side="left")
        self.choice = ttk.Combobox(form, textvariable=self.status, width=16, state="disabled")
        self.choice.pack(side="left", padx=5)
        ttk.Label(form, text="Nota de triagem").pack(side="left")
        self.entry = ttk.Entry(form, textvariable=self.note, state="disabled")
        self.entry.pack(side="left", fill="x", expand=True, padx=5)
        self.save_button = ttk.Button(form, text="Registrar mudança", command=self.advance, state="disabled")
        self.save_button.pack(side="left")
        ttk.Button(form, text="Atualizar fila", command=self.refresh).pack(side="left", padx=(5, 0))
        history_box = ttk.LabelFrame(self.frame, text="Histórico do chamado selecionado (UTC)")
        history_box.pack(fill="both", expand=True)
        self.log = tk.Text(history_box, height=4, wrap="word", state="disabled",
                           bg="#111a17", fg="#ddf4e7", relief="flat")
        bar = ttk.Scrollbar(history_box, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.log.pack(fill="both", expand=True)
        ttk.Label(self.frame, textvariable=self.message).pack(anchor="w", pady=(5, 0))
        self.refresh()

    def prepare(self, key):
        self.pending_key = key
        self.origin.set(f"Alerta de autenticação selecionado: {key[0]}")
        self.message.set("")
        self.create_note.set("")
        self.create_button.configure(state="normal")

    def refresh(self, selected_id=None):
        selection = self.tree.selection()
        target = str(selected_id) if selected_id is not None else (selection[0] if selection else "")
        try:
            now = datetime.now(UTC)
            tickets = list_incidents(self.database, now=now)
            metrics = summarize(tickets, first_triage_times(self.database), now=now)
        except (OSError, ValueError, sqlite3.Error):
            self.message.set("Não foi possível ler a fila local.")
            return
        self.tree.delete(*self.tree.get_children())
        self.current = {str(ticket.id): ticket for ticket in tickets}
        for key, ticket in self.current.items():
            label = sla(ticket, now=now)
            self.tree.insert("", "end", iid=key, values=(
                f"#{key}", ticket.success_id, ticket.priority, STATES[ticket.status], ticket.due_at, label,
            ))
        self.summary.set(
            f"{metrics.opened} aberto(s) • {metrics.overdue} em atraso • {metrics.total} no total",
        )
        percent = metrics.sla_percent
        contained = f"{percent:.1f}% ({metrics.closed_in_time}/{metrics.closed})" if percent is not None else "—"
        first = metrics.median_triage_seconds
        self.metrics.set(
            f"Mediana até a primeira triagem: {format_time(first)} (n={metrics.triaged})"
            f"   |   Encerrados no SLA: {contained}"
        )
        if target in self.current:
            self.tree.selection_set(target)
            self.tree.see(target)
        self.selected()

    def selected(self, _event=None):
        selection = self.tree.selection()
        ticket = self.current.get(selection[0]) if selection else None
        self.case_button.configure(state="normal" if ticket else "disabled")
        values = [STATES[key] for key in NEXT[ticket.status]] if ticket else []
        self.choice.configure(state="readonly" if values else "disabled", values=values)
        self.status.set(values[0] if values else "")
        self.entry.configure(state="normal" if values else "disabled")
        self.save_button.configure(state="normal" if values else "disabled")
        self.note.set("")
        try:
            lines = history(self.database, ticket.id) if ticket else []
        except (OSError, sqlite3.Error):
            lines = []
            self.message.set("Não foi possível ler o histórico local.")
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.insert("1.0", "\n".join(
            f"{stamp} · {STATES[state]} · {note}" for state, stamp, note in lines
        ))
        self.log.configure(state="disabled")

    def show_case(self):
        import tkinter as tk
        from tkinter import ttk

        selection = self.tree.selection()
        ticket = self.current.get(selection[0]) if selection else None
        if ticket is None:
            return None
        try:
            rows = timeline(self.database, (ticket.success_id, ticket.rule, ticket.version))
        except (OSError, ValueError, sqlite3.Error):
            self.message.set("Não foi possível ler as evidências locais.")
            return None
        if not rows:
            self.message.set("Linha do tempo disponível apenas para o alerta da amostra fictícia.")
            return None

        window = tk.Toplevel(self.frame)
        window.title(f"Caso fictício · Chamado #{ticket.id}")
        window.transient(self.frame.winfo_toplevel())
        body = ttk.Frame(window, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Linha do tempo (UTC) · fontes fictícias", style="Heading.TLabel").pack(anchor="w")
        grid = ttk.Treeview(body, columns=("hora", "id", "fonte", "evento"),
                            show="headings", height=6)
        for name, heading, width in (("hora", "Horário", 155), ("id", "ID", 70),
                                     ("fonte", "Fonte", 130), ("evento", "Evento", 260)):
            grid.heading(name, text=heading)
            grid.column(name, width=width)
        for row in rows:
            grid.insert("", "end", values=(row.timestamp, row.id, row.stream, row.description))
        grid.pack(fill="both", expand=True, pady=8)
        ttk.Label(
            body, text="Mesma conta e origem, em até dez minutos após o login. "
            "Um registro negado ou permitido não confirma comprometimento.",
            wraplength=595,
        ).pack(anchor="w")
        ttk.Button(body, text="Fechar", command=window.destroy).pack(anchor="e", pady=(6, 0))
        return window, grid

    def create(self):
        if self.pending_key is None:
            return
        try:
            key, created = open_incident(
                self.database, self.pending_key, self.priority.get(), self.create_note.get(),
            )
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.show_error(exc)
            return
        self.create_note.set("")
        self.refresh(key)
        self.message.set(f"Chamado #{key} aberto." if created else f"O alerta já tem o chamado #{key}.")

    def advance(self):
        selection = self.tree.selection()
        status = next((key for key, label in STATES.items() if label == self.status.get()), None)
        if not selection or status is None:
            return
        try:
            advance_incident(self.database, int(selection[0]), status, self.note.get())
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.show_error(exc)
            return
        self.refresh(selection[0])
        self.message.set("Mudança registrada no histórico.")

    def show_error(self, error):
        self.message.set({
            "invalid_note": f"Informe uma nota fictícia de 1 a {MAX_NOTE} caracteres.",
            "invalid_transition": "Mudança não permitida. Atualize a fila.",
            "invalid_clock": "Horário anterior ao histórico. Confira o relógio local.",
            "unknown_alert": "Alerta não encontrado no banco.",
        }.get(str(error), "Não foi possível salvar o chamado local."))


def format_time(value: int | float | None) -> str:
    if value is None:
        return "—"
    seconds = int(value)
    minutes, remainder = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min" if hours else (
        f"{minutes} min {remainder} s" if minutes else f"{value:g} s"
    )
