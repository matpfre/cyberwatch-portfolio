"""Offline desktop UI; Tk is loaded only when opening the panel."""
from pathlib import Path
import sqlite3

from cyberwatch.review import MAX_NOTE, STATUSES, iter_reviews, save_review
from cyberwatch.storage import iter_alerts, iter_events

ALL = "Todos"
OUTCOME = {"failure": "Falha", "success": "Sucesso"}
STATUS = {"novo": "Novo", **STATUSES}


def matches(query: str, *values: str) -> bool:
    terms = query.casefold().split()
    haystack = " ".join(values).casefold()
    return all(term in haystack for term in terms)


def alert_key(alert: dict) -> tuple[str, str, int]:
    return alert["success_id"], alert["rule"], alert["version"]


def load_panel(database: Path):
    return list(iter_events(database)), list(iter_alerts(database)), {
        (eid, rule, version): (note, date)
        for eid, rule, version, note, date in iter_reviews(database)
    }


class Panel:
    def __init__(self, root, database: Path):
        import tkinter as tk
        from tkinter import ttk

        self.root, self.database = root, database
        self.events, self.alerts, self.reviews = load_panel(database)
        self.event_by_id = {row[0]: row for row in self.events}
        self.visible = {}
        root.title("CyberWatch | Laboratório defensivo")
        root.geometry("1050x720")
        root.minsize(780, 625)
        from cyberwatch.theme import GREEN, SURFACE, TEXT, apply

        apply(root)
        shell = ttk.Frame(root, padding=16)
        shell.pack(fill="both", expand=True)
        ttk.Label(shell, text="CyberWatch", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(shell, text="LABORATÓRIO DEFENSIVO  //  DADOS FICTÍCIOS  //  SOMENTE LOCAL", style="Meta.TLabel").pack(anchor="w", pady=(4, 12))
        self.summary = tk.StringVar(root)
        ttk.Label(shell, textvariable=self.summary).pack(anchor="w", pady=(0, 10))
        tabs = ttk.Notebook(shell)
        tabs.pack(fill="both", expand=True)
        alerts_tab, events_tab = ttk.Frame(tabs, padding=10), ttk.Frame(tabs, padding=10)
        tabs.add(alerts_tab, text="Alertas e revisão")
        tabs.add(events_tab, text="Eventos")
        tabs.enable_traversal()
        self.tabs = tabs
        self.alert_query, self.alert_status = self._filters(
            alerts_tab, "Status", list(STATUS.values()), self.refresh_alerts,
        )
        self.alert_tree = self._table(alerts_tab, [
            ("id", "Sucesso", 105), ("timestamp", "Horário UTC", 160),
            ("principal", "Usuário", 100), ("source", "Origem", 100),
            ("severity", "Severidade", 78), ("status", "Revisão", 112),
        ], 5)
        self.alert_tree.bind("<<TreeviewSelect>>", self.select_alert)
        self.alert_empty = tk.StringVar(root)
        ttk.Label(alerts_tab, textvariable=self.alert_empty).pack(anchor="w", pady=(3, 2))

        evidence_box = ttk.LabelFrame(alerts_tab, text="Evidência do alerta selecionado", padding=7)
        evidence_box.pack(fill="both", expand=True, pady=(5, 7))
        self.evidence = tk.Text(evidence_box, height=5, wrap="word", state="disabled",
                                bg=SURFACE, fg=TEXT, insertbackground=GREEN,
                                relief="flat", padx=6, pady=5)
        scroll = ttk.Scrollbar(evidence_box, command=self.evidence.yview)
        scroll.pack(side="right", fill="y")
        self.evidence.configure(yscrollcommand=scroll.set)
        self.evidence.pack(side="left", fill="both", expand=True)
        form = ttk.Frame(alerts_tab)
        form.pack(fill="x")
        ttk.Label(form, text="Classificação").grid(row=0, column=0, sticky="w")
        self.choice = tk.StringVar(root, value=STATUSES["revisado"])
        self.review_combo = ttk.Combobox(form, textvariable=self.choice, state="disabled",
                                         values=list(STATUSES.values()), width=16)
        self.review_combo.grid(row=0, column=1, sticky="w", padx=7)
        ttk.Label(form, text=f"Nota fictícia (até {MAX_NOTE} caracteres)").grid(
            row=1, column=0, sticky="w", pady=(4, 0),
        )
        self.note = tk.StringVar(root)
        self.note_entry = ttk.Entry(form, textvariable=self.note, state="disabled")
        self.note_entry.grid(row=1, column=1, sticky="ew", padx=7, pady=(4, 0))
        form.columnconfigure(1, weight=1)
        self.save_button = ttk.Button(form, text="Salvar revisão", command=self.save, state="disabled")
        self.save_button.grid(row=1, column=2, pady=(4, 0))
        self.incident_button = ttk.Button(
            form, text="Levar à fila", command=self.queue_alert, state="disabled",
        )
        self.incident_button.grid(row=0, column=2, sticky="e")
        self.message = tk.StringVar(root)
        ttk.Label(alerts_tab, textvariable=self.message).pack(anchor="w", pady=(5, 0))

        self.event_query, self.event_outcome = self._filters(
            events_tab, "Resultado", list(OUTCOME.values()), self.refresh_events,
        )
        self.event_tree = self._table(events_tab, [
            ("id", "Evento", 105), ("timestamp", "Horário UTC", 160),
            ("principal", "Usuário", 100), ("source", "Origem", 100), ("outcome", "Resultado", 100),
        ], 14, expandable=True)
        self.event_empty = tk.StringVar(root)
        ttk.Label(events_tab, textvariable=self.event_empty).pack(anchor="w")
        self.refresh_events()
        self.refresh_alerts()

        from cyberwatch.http_challenge_panel import build_http_challenge_tab
        from cyberwatch.http_panel import add_http_tab

        from cyberwatch.lab_panel import add_lab_tab

        from cyberwatch.incident_panel import IncidentPanel

        self.http_tab = add_http_tab(tabs, database)
        self.lab_tab = add_lab_tab(tabs)
        self.challenge_tab = build_http_challenge_tab(tabs)
        self.incident_panel = IncidentPanel(tabs, database)

    def _filters(self, parent, label, values, refresh):
        import tkinter as tk
        from tkinter import ttk

        row = ttk.Frame(parent)
        row.pack(fill="x", pady=(0, 8))
        query, option = tk.StringVar(self.root), tk.StringVar(self.root, value=ALL)
        ttk.Label(row, text="Buscar ID, usuário ou origem").pack(side="left", padx=(0, 6))
        ttk.Entry(row, textvariable=query).pack(side="left", fill="x", expand=True)
        ttk.Label(row, text=label).pack(side="left", padx=7)
        ttk.Combobox(row, textvariable=option, values=[ALL, *values], state="readonly",
                     width=16).pack(side="left")
        for var in (query, option):
            var.trace_add("write", lambda *_: refresh())
        return query, option

    @staticmethod
    def _table(parent, columns, height, expandable=False):
        from tkinter import ttk

        frame = ttk.Frame(parent)
        frame.pack(fill="both" if expandable else "x", expand=expandable)
        tree = ttk.Treeview(frame, columns=[spec[0] for spec in columns],
                            height=height, show="headings", selectmode="browse")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        for key, title, width in columns:
            tree.heading(key, text=title)
            tree.column(key, minwidth=width // 2, width=width)
        scroll.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        return tree

    def refresh_events(self):
        self.event_tree.delete(*self.event_tree.get_children())
        for eid, stamp, principal, source, outcome in self.events:
            label = OUTCOME[outcome]
            if self.event_outcome.get() not in (ALL, label) or not matches(
                self.event_query.get(), eid, principal, source,
            ):
                continue
            self.event_tree.insert("", "end", iid=eid, values=(eid, stamp, principal, source, label))
        self.event_empty.set("" if self.event_tree.get_children()
                             else "Nenhum evento corresponde aos filtros." if self.events
                             else "Nenhum evento importado.")

    def refresh_alerts(self):
        self.alert_tree.delete(*self.alert_tree.get_children())
        self.visible.clear()
        pending = sum(a["status"] == "novo" for a in self.alerts)
        self.summary.set(f"{len(self.events)} eventos    |    {len(self.alerts)} alertas    |    {pending} novos")
        for alert in self.alerts:
            label = STATUS.get(alert["status"], alert["status"])
            if self.alert_status.get() not in (ALL, label) or not matches(
                self.alert_query.get(), alert["success_id"], alert["principal"], alert["source"],
            ):
                continue
            iid = self.alert_tree.insert("", "end", values=(
                alert["success_id"], alert["timestamp"], alert["principal"], alert["source"],
                "Média" if alert["severity"] == "media" else alert["severity"], label,
            ))
            self.visible[iid] = alert
        self.alert_empty.set("" if self.visible else "Nenhum alerta corresponde aos filtros."
                             if self.alerts else "Nenhum alerta gravado. Rode o comando detect após importar.")
        self.select_alert()

    def select_alert(self, _event=None):
        selection = self.alert_tree.selection()
        alert = self.visible.get(selection[0]) if selection else None
        enabled = alert is not None
        self.review_combo.configure(state="readonly" if enabled else "disabled")
        self.note_entry.configure(state="normal" if enabled else "disabled")
        self.save_button.configure(state="normal" if enabled else "disabled")
        self.incident_button.configure(state="normal" if enabled else "disabled")
        lines = ["Selecione um alerta. Um alerta não confirma um incidente."]
        note = ""
        choice = STATUSES["revisado"]
        if alert is not None:
            key = alert_key(alert)
            lines = [
                f"Regra: {alert['rule']} (v{alert['version']}) | Janela: {alert['window_seconds']} s",
                f"Sucesso: {alert['success_id']} às {alert['timestamp']}",
                "Falhas anteriores:",
            ]
            for eid in alert["failure_ids"]:
                row = self.event_by_id.get(eid)
                lines.append(f"  {eid} | {row[1]}" if row else f"  {eid} | registro indisponível")
            if key in self.reviews:
                note, stamp = self.reviews[key]
                lines.append(f"Última revisão (UTC): {stamp}")
            choice = STATUSES.get(alert["status"], choice)
        self.note.set(note)
        self.choice.set(choice)
        self.evidence.configure(state="normal")
        self.evidence.delete("1.0", "end")
        self.evidence.insert("1.0", "\n".join(lines))
        self.evidence.configure(state="disabled")

    def queue_alert(self):
        selection = self.alert_tree.selection()
        alert = self.visible.get(selection[0]) if selection else None
        if alert is not None:
            self.incident_panel.prepare(alert_key(alert))
            self.incident_panel.refresh()
            self.tabs.select(self.incident_panel.frame)

    def save(self):
        selection = self.alert_tree.selection()
        alert = self.visible.get(selection[0]) if selection else None
        if alert is None:
            return
        key = alert_key(alert)
        status = next(k for k, label in STATUSES.items() if label == self.choice.get())
        try:
            save_review(self.database, key, status, self.note.get())
        except ValueError as exc:
            self.message.set(f"Escreva uma nota de 1 a {MAX_NOTE} caracteres."
                             if str(exc) == "invalid_note" else "Alerta não encontrado no banco.")
            return
        except (OSError, sqlite3.Error):
            self.message.set("Não foi possível salvar a revisão no banco local.")
            return
        try:
            self.alerts = list(iter_alerts(self.database))
            self.reviews = {(eid, rule, version): (note, stamp) for eid, rule, version, note, stamp
                            in iter_reviews(self.database)}
        except (OSError, sqlite3.Error, ValueError):
            self.message.set("Revisão salva. Reabra o painel para atualizar os dados.")
            return
        self.refresh_alerts()
        for iid, candidate in self.visible.items():
            if alert_key(candidate) == key:
                self.alert_tree.selection_set(iid)
                self.alert_tree.focus(iid)
                self.alert_tree.see(iid)
                break
        self.message.set(f"Revisão de {alert['success_id']} salva no SQLite.")


def launch(database: Path) -> int:
    import sys

    try:
        import tkinter as tk
    except ImportError:
        print("Erro: tkinter_indisponivel (consulte o README)", file=sys.stderr)
        return 1
    try:
        root = tk.Tk()
    except tk.TclError:
        print("Erro: interface_grafica_indisponivel", file=sys.stderr)
        return 1
    try:
        Panel(root, database)
        root.mainloop()
    except (OSError, sqlite3.Error, ValueError):
        root.destroy()
        print("Erro: database_error (importe uma amostra primeiro)", file=sys.stderr)
        return 1
    return 0
