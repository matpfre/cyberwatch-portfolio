from contextlib import closing
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from cyberwatch.panel import ALL, Panel, load_panel, matches
from cyberwatch.review import iter_reviews, save_review
from cyberwatch.storage import detect_alerts, import_jsonl, iter_alerts

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/auth-demo.jsonl"
KEY = ("evt-004", "falhas-seguidas-de-sucesso", 1)


class PanelDataTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "painel #1.sqlite"

    def demo(self):
        import_jsonl(FIXTURE, self.db)
        detect_alerts(self.db)

    def test_load_existing_events_without_running_detection(self):
        import_jsonl(FIXTURE, self.db)
        events, alerts, notes = load_panel(self.db)
        self.assertEqual((len(events), alerts, notes), (10, [], {}))
        with closing(sqlite3.connect(self.db)) as conn:
            self.assertEqual(conn.execute("SELECT name FROM sqlite_schema WHERE name='alerts'").fetchall(), [])

    def test_review_persists_and_detector_never_reclassifies(self):
        self.demo()
        save_review(self.db, KEY, "falso_positivo", "  Simulação: usuário reconheceu o acesso.  ")
        self.assertEqual(detect_alerts(self.db), (0, 0))
        events, alerts, notes = load_panel(self.db)
        note, stamp = notes[KEY]
        self.assertEqual((alerts[0]["status"], note), (
            "falso_positivo", "Simulação: usuário reconheceu o acesso.",
        ))
        self.assertRegex(stamp, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(alerts[0]["failure_ids"], [row[0] for row in events[:3]])

    def test_can_correct_a_classification_without_duplicate_note(self):
        self.demo()
        save_review(self.db, KEY, "revisado", "Primeira revisão")
        save_review(self.db, KEY, "falso_positivo", "Revisão corrigida")
        self.assertEqual(list(iter_reviews(self.db))[0][3], "Revisão corrigida")
        self.assertEqual(len(list(iter_reviews(self.db))), 1)
        self.assertEqual(list(iter_alerts(self.db))[0]["status"], "falso_positivo")

    def test_invalid_review_leaves_database_unchanged(self):
        self.demo()
        for status, note in (("novo", "ok"), ("revisado", " "), ("revisado", "a" * 501),
                             ("revisado", "a\x00z")):
            with self.subTest(status=status, size=len(note)):
                with self.assertRaises(ValueError):
                    save_review(self.db, KEY, status, note)
        self.assertFalse(list(iter_reviews(self.db)))
        self.assertEqual(list(iter_alerts(self.db))[0]["status"], "novo")

    def test_unknown_alert_cannot_be_created(self):
        self.demo()
        with self.assertRaisesRegex(ValueError, "unknown_alert"):
            save_review(self.db, ("not-found", *KEY[1:]), "revisado", "Teste")
        self.assertEqual(len(list(iter_alerts(self.db))), 1)

    def test_failed_note_write_rolls_back_status(self):
        self.demo()
        save_review(self.db, KEY, "revisado", "Original")
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("""
                CREATE TRIGGER unavailable_note BEFORE UPDATE ON alert_reviews
                BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END
            """)
        with self.assertRaises(sqlite3.Error):
            save_review(self.db, KEY, "falso_positivo", "No effect")
        self.assertEqual(list(iter_alerts(self.db))[0]["status"], "revisado")
        self.assertEqual(list(iter_reviews(self.db))[0][3], "Original")

    def test_search_trims_and_combines_independent_fields(self):
        self.assertTrue(matches("   EVT-004   DESK ", "evt-004", "demo-a", "demo-desk"))
        self.assertFalse(matches("evt-004 ausente", "evt-004", "demo-a", "demo-desk"))
        self.assertTrue(matches("", "evt-004"))


@unittest.skipUnless(os.environ.get("CYBERWATCH_GUI_TEST") == "1", "set CYBERWATCH_GUI_TEST=1 with a display")
class PanelGUITests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk

        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "demo.sqlite"

    def test_widget_flow_filters_evidence_save_and_reopen(self):
        import_jsonl(FIXTURE, self.db)
        detect_alerts(self.db)
        panel = Panel(self.root, self.db)
        self.root.update()
        self.assertTrue(self.root.winfo_viewable())
        self.assertEqual(len(panel.event_tree.get_children()), 10)
        panel.event_outcome.set("Sucesso")
        panel.event_query.set("EVT-004")
        self.assertEqual(panel.event_tree.get_children(), ("evt-004",))
        panel.alert_query.set("ausente")
        self.assertIn("filtros", panel.alert_empty.get())
        self.assertTrue(panel.save_button.instate(["disabled"]))
        panel.alert_query.set("")
        panel.alert_status.set("Novo")
        alert, = panel.alert_tree.get_children()
        panel.alert_tree.selection_set(alert)
        self.root.update()
        self.assertFalse(panel.save_button.instate(["disabled"]))
        evidence = panel.evidence.get("1.0", "end")
        for eid in ("evt-001", "evt-002", "evt-003", "evt-004"):
            self.assertIn(eid, evidence)
        panel.save_button.invoke()
        self.assertIn("Escreva uma nota", panel.message.get())
        panel.choice.set("Falso positivo")
        panel.note.set("Acesso fictício reconhecido")
        panel.save_button.invoke()
        self.root.update()
        self.assertIn("salva no SQLite", panel.message.get())
        self.assertEqual(panel.alert_tree.get_children(), ())
        panel.alert_status.set(ALL)
        self.assertEqual(len(panel.alert_tree.get_children()), 1)

        for child in self.root.winfo_children():
            child.destroy()
        reopened = Panel(self.root, self.db)
        reopened.alert_status.set("Falso positivo")
        selected, = reopened.alert_tree.get_children()
        reopened.alert_tree.selection_set(selected)
        self.root.update()
        self.assertEqual(reopened.note.get(), "Acesso fictício reconhecido")
        self.assertEqual(reopened.choice.get(), "Falso positivo")

    def test_incident_tab_records_a_manual_workflow(self):
        import_jsonl(FIXTURE, self.db)
        detect_alerts(self.db)
        panel = Panel(self.root, self.db)
        row, = panel.alert_tree.get_children()
        panel.alert_tree.selection_set(row)
        self.root.update()
        panel.incident_button.invoke()
        self.root.update()
        queue = panel.incident_panel
        self.assertEqual(panel.tabs.tab(panel.tabs.select(), "text"), "Fila de incidentes")
        self.assertIn("evt-004", queue.origin.get())
        queue.create_button.invoke()
        self.assertIn("Informe uma nota", queue.message.get())
        queue.create_note.set("Falhas fictícias para analisar")
        queue.create_button.invoke()
        self.root.update()
        self.assertIn("1 aberto", queue.summary.get())
        window, grid = queue.show_case()
        self.assertEqual(len(grid.get_children()), 6)
        self.assertIn("res-03", grid.item(grid.get_children()[-1], "values"))
        window.destroy()
        queue.note.set("Evidências revisadas")
        queue.save_button.invoke()
        self.root.update()
        queue.status.set("Falso positivo")
        queue.note.set("Usuário fictício reconheceu o acesso")
        queue.save_button.invoke()
        self.root.update()
        self.assertIn("0 aberto", queue.summary.get())
        self.assertIn("100.0% (1/1)", queue.metrics.get())
        self.assertIn("(n=1)", queue.metrics.get())
        self.assertIn("Falso positivo", queue.log.get("1.0", "end"))
        self.assertIn("Encerrado no prazo", queue.tree.item("1", "values"))
        for child in self.root.winfo_children():
            child.destroy()
        reopened = Panel(self.root, self.db)
        reopened.incident_panel.refresh(1)
        self.assertIn("Evidências revisadas", reopened.incident_panel.log.get("1.0", "end"))

    def test_http_tab_filters_route_and_clicks_alert_marker(self):
        from types import SimpleNamespace

        import_jsonl(FIXTURE, self.db)
        panel = Panel(self.root, self.db)
        panel.tabs.select(2)
        self.root.update()
        self.assertEqual(panel.tabs.tab(2, "text"), "Tráfego HTTP")
        http = panel.http_tab
        self.assertEqual(http.route.get(), "GET /analytics")
        self.assertIn("Normal", http.current.cget("text"))
        http.minute.current(1)
        http.minute.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertIn("230 requisições", http.current.cget("text"))
        self.assertIn("Pico sem degradação", http.current.cget("text"))
        http.select_point(SimpleNamespace(x=http.positions[2]))
        self.assertIn("Alerta de sobrecarga", http.current.cget("text"))
        self.assertIn("latência p95 elevada", http.evidence.cget("text"))
        http.route.set("GET /sales")
        http.route.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(len(http.positions), 1)
        self.assertIn("43 requisições", http.current.cget("text"))
        self.assertFalse(list(iter_reviews(self.db)))

    def test_http_review_compares_prior_window_and_persists_after_reopen(self):
        import_jsonl(FIXTURE, self.db)
        panel = Panel(self.root, self.db)
        panel.tabs.select(2)
        self.root.update()
        tab = panel.http_tab
        self.assertTrue(tab.save_button.instate(["disabled"]))
        tab.minute.current(2)
        tab.minute.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertIn("10:04 UTC", tab.previous.cget("text"))
        self.assertIn("Pico sem degradação", tab.previous.cget("text"))
        self.assertIn("10:05 UTC", tab.current.cget("text"))
        self.assertTrue(tab.save_button.winfo_viewable())
        self.assertFalse(tab.save_button.instate(["disabled"]))
        tab.note.set("Sobrecarga observada. Causa ainda desconhecida.")
        tab.redraw()
        self.assertIn("Causa ainda desconhecida.", tab.note.get())
        tab.save_button.invoke()
        self.assertIn("Revisado", tab.review_status.cget("text"))
        for child in self.root.winfo_children():
            child.destroy()
        reopened = Panel(self.root, self.db)
        reopened.tabs.select(2)
        self.root.update()
        tab = reopened.http_tab
        tab.minute.current(2)
        tab.minute.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(tab.note.get(), "Sobrecarga observada. Causa ainda desconhecida.")
        self.assertEqual(tab.classification.get(), "Revisado")

    def test_response_and_rule_are_hidden_until_submit_and_reset_for_new_case(self):
        import tkinter as tk
        from tkinter import ttk

        root = self.root
        import_jsonl(FIXTURE, self.db)
        panel = Panel(root, self.db)
        notebook = panel.tabs
        frame = panel.challenge_tab
        notebook.select(frame)
        self.assertEqual(notebook.tab(frame, "text"), "Modo desafio")

        def walk(widget):
            for child in widget.winfo_children():
                yield child
                yield from walk(child)

        widgets = list(walk(frame))
        combo = next(widget for widget in widgets if isinstance(widget, ttk.Combobox))
        submit = next(widget for widget in widgets if isinstance(widget, ttk.Button)
                      and widget.cget("text") == "Revelar resposta")
        yes, no = [widget for widget in widgets if isinstance(widget, ttk.Radiobutton)]
        canvas = next(widget for widget in widgets if isinstance(widget, tk.Canvas))

        def visible_text():
            return " ".join(
                str(root.getvar(widget.cget("textvariable")))
                for widget in widgets if isinstance(widget, ttk.Label) and widget.cget("textvariable")
            )

        def markers():
            return [item for item in canvas.find_all() if canvas.type(item) == "polygon"]

        root.update()
        self.assertTrue(submit.instate(["disabled"]))
        self.assertNotIn("Resposta esperada", visible_text())
        self.assertEqual(markers(), [])
        yes.invoke()
        self.assertTrue(submit.instate(["!disabled"]))
        submit.invoke()
        self.assertIn("Você acertou", visible_text())
        self.assertIn("Alerta correto", visible_text())
        self.assertEqual(len(markers()), 3)
        self.assertTrue(yes.instate(["disabled"]))
        combo.current(2)
        combo.event_generate("<<ComboboxSelected>>")
        root.update()
        self.assertNotIn("Resposta esperada", visible_text())
        self.assertEqual(markers(), [])
        self.assertTrue(submit.instate(["disabled"]))
        no.invoke()
        submit.invoke()
        self.assertIn("Você acertou", visible_text())
        self.assertIn("Falso alarme", visible_text())

    def test_challenge_replay_pauses_steps_resets_and_stops_on_destroy(self):
        import tkinter as tk
        from tkinter import ttk

        root = self.root
        import_jsonl(FIXTURE, self.db)
        panel = Panel(root, self.db)
        frame = panel.challenge_tab
        panel.tabs.select(frame)
        root.update()

        def walk(widget):
            for child in widget.winfo_children():
                yield child
                yield from walk(child)

        widgets = list(walk(frame))
        buttons = {widget.cget("text"): widget for widget in widgets if isinstance(widget, ttk.Button)}
        combo = next(widget for widget in widgets if isinstance(widget, ttk.Combobox))
        yes = next(widget for widget in widgets if isinstance(widget, ttk.Radiobutton))
        chart = next(widget for widget in widgets if isinstance(widget, tk.Canvas))

        def graph_labels():
            return [chart.itemcget(item, "text") for item in chart.find_all() if chart.type(item) == "text"]

        def visible_text():
            return " ".join(
                str(root.getvar(widget.cget("textvariable")))
                for widget in widgets if isinstance(widget, ttk.Label) and widget.cget("textvariable")
            )

        def timer_ids():
            return set(root.tk.splitlist(root.tk.call("after", "info")))

        with patch("cyberwatch.http_replay.INTERVAL_MS", 60_000):
            existing_timers = timer_ids()
            buttons["Reproduzir"].invoke()
            self.assertIn("10:03", graph_labels())
            self.assertNotIn("10:04", graph_labels())
            self.assertTrue(yes.instate(["disabled"]))
            self.assertEqual(len(timer_ids() - existing_timers), 1)
            buttons["Pausar"].invoke()
            self.assertEqual(timer_ids(), existing_timers)
            self.assertIn("Pausado · 1/4", visible_text())
            self.assertNotIn("10:04", graph_labels())
            buttons["Avançar 1 minuto"].invoke()
            self.assertIn("10:04", graph_labels())
            self.assertNotIn("10:05", graph_labels())
            buttons["Avançar 1 minuto"].invoke()
            self.assertIn("10:05", graph_labels())
            self.assertNotIn("10:06", graph_labels())
            self.assertTrue(yes.instate(["!disabled"]))
            self.assertNotIn("Resposta esperada", visible_text())
            self.assertNotIn("polygon", [chart.type(item) for item in chart.find_all()])
            buttons["Avançar 1 minuto"].invoke()
            self.assertIn("Concluído · 4/4", visible_text())
            self.assertIn("10:06", graph_labels())
            self.assertEqual(timer_ids(), existing_timers)
            yes.invoke()
            buttons["Revelar resposta"].invoke()
            self.assertIn("Alerta correto", visible_text())

            buttons["Reproduzir"].invoke()
            self.assertNotIn("Resposta esperada", visible_text())
            combo.current(2)
            combo.event_generate("<<ComboboxSelected>>")
            root.update()
            self.assertEqual(timer_ids(), existing_timers)
            self.assertIn("Todas as janelas", visible_text())
            self.assertIn("700 ms", visible_text())
            buttons["Reproduzir"].invoke()
            self.assertEqual(len(timer_ids() - existing_timers), 1)
            frame.destroy()
            self.assertEqual(timer_ids(), existing_timers)

    def test_export_http_report_uses_only_the_saved_review(self):
        import_jsonl(FIXTURE, self.db)
        panel = Panel(self.root, self.db)
        panel.tabs.select(2)
        self.root.update()
        tab = panel.http_tab
        tab.minute.current(2)
        tab.redraw()
        self.assertTrue(tab.export_button.instate(["disabled"]))
        tab.note.set("Nota salva para o relatório.")
        tab.save_button.invoke()
        self.assertTrue(tab.export_button.winfo_viewable())
        self.assertFalse(tab.export_button.instate(["disabled"]))
        path = self.db.with_suffix(".md")
        with patch("tkinter.filedialog.asksaveasfilename", return_value=str(path)) as dialog:
            tab.note.set("Rascunho não salvo.")
            tab.export_button.invoke()
            dialog.assert_not_called()
            self.assertIn("Salve as alterações", tab.review_status.cget("text"))
            tab.note.set("Nota salva para o relatório.")
            tab.export_button.invoke()
            dialog.assert_called_once()
        report = path.read_text(encoding="utf-8")
        self.assertIn("Nota salva para o relatório.", report)
        self.assertNotIn("Rascunho", report)
        self.assertIn("10:04:00Z", report)

    def test_lab_buttons_make_real_requests_and_refresh_theme_widgets(self):
        import_jsonl(FIXTURE, self.db)
        panel = Panel(self.root, self.db)
        panel.tabs.select(3)
        self.root.update()
        self.assertEqual(panel.tabs.tab(3, "text"), "Laboratório HTTP")
        lab = panel.lab_tab
        self.addCleanup(lab.session.close)
        self.assertFalse(lab.session.active)
        lab.buttons["post"].invoke()
        lab.buttons["invalid"].invoke()
        lab.buttons["analytics"].invoke()
        self.root.update()
        self.assertIn("3 envios", lab.status.cget("text"))
        self.assertIn("1 respostas 4xx", lab.status.cget("text"))
        self.assertIn('"sales": 1', lab.response.cget("text"))
        self.assertEqual(len(lab.table.get_children()), 3)
        self.assertGreater(len(lab.chart.find_all()), 4)
        self.assertEqual(lab.table.item("2", "tags"), ("client",))
        lab.reset_button.invoke()
        self.assertFalse(lab.session.active)
        self.assertFalse(lab.table.get_children())

    def test_lab_round_launches_a_live_query_and_cancels_on_stop(self):
        import time

        import_jsonl(FIXTURE, self.db)
        panel = Panel(self.root, self.db)
        panel.tabs.select(3)
        self.root.update()
        lab = panel.lab_tab
        from cyberwatch.theme import GREEN, SURFACE, TEXT

        self.assertIn("1–60", lab.count_label.cget("text"))
        self.assertIn("1–120 s", lab.duration_label.cget("text"))
        self.assertIn("1 consulta por segundo", lab.round_limit.cget("text"))
        self.assertEqual(lab.count.get(), "50")
        self.assertEqual(lab.duration.get(), "60")
        for field in (lab.count, lab.duration):
            self.assertEqual((field.cget("foreground"), field.cget("background")), (TEXT, SURFACE))
            self.assertEqual(field.cget("insertbackground"), GREEN)
            self.assertEqual(field.cget("disabledforeground"), TEXT)
        def type_entry(field, value):
            field.delete(0, "end")
            # This is the native Tk entry binding for printable keyboard input.
            self.root.tk.call("::tk::EntryInsert", str(field), value)
            self.assertEqual(field.get(), value)
        type_entry(lab.count, "4")
        type_entry(lab.duration, "3")
        lab.start_button.invoke()
        self.assertIn("pelo menos 4 segundos", lab.round_status.cget("text"))
        self.assertFalse(lab.session.active)
        type_entry(lab.duration, "4")
        lab.start_button.invoke()
        self.assertIn("primeira consulta em 1 s", lab.round_status.cget("text"))
        self.assertTrue(lab.buttons["post"].instate(["disabled"]))
        limit = time.monotonic() + 4
        while not lab.session.total and time.monotonic() < limit:
            self.root.update()
            time.sleep(0.02)
        self.assertEqual(lab.session.total, 1)
        response = lab.session.history[-1]
        self.assertEqual((response.method, response.route, response.status), ("GET", "/analytics", 200))
        lab.stop_button.invoke()
        self.assertEqual(lab.round.phase, "stopped")
        self.assertIsNone(lab.round.pending)
        self.assertIn("1/4", lab.round_status.cget("text"))
        self.assertTrue(lab.buttons["post"].instate(["!disabled"]))

    def test_empty_database_shows_explanations_and_disables_review(self):
        source = self.db.with_suffix(".jsonl")
        source.write_text("invalid\n", encoding="utf-8")
        import_jsonl(source, self.db)
        panel = Panel(self.root, self.db)
        self.root.update()
        self.assertIn("Nenhum evento", panel.event_empty.get())
        self.assertIn("Nenhum alerta", panel.alert_empty.get())
        self.assertTrue(panel.save_button.instate(["disabled"]))
