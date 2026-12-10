from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
import sqlite3
import tempfile
import unittest

from cyberwatch.incidents import advance_incident, history, list_incidents, open_incident, sla
from cyberwatch.storage import detect_alerts, import_jsonl, iter_alerts

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "auth-demo.jsonl"
ALERT = ("evt-004", "falhas-seguidas-de-sucesso", 1)
NOW = datetime(2030, 1, 1, tzinfo=UTC)


class IncidentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "soc-demo.sqlite"
        import_jsonl(FIXTURE, self.db)
        detect_alerts(self.db)

    def test_fictitious_ticket_has_deadline_and_does_not_duplicate_or_change_alert(self):
        self.assertEqual(list_incidents(self.db), [])
        with closing(sqlite3.connect(self.db)) as conn:
            self.assertIsNone(conn.execute("SELECT name FROM sqlite_schema WHERE name='incidents'").fetchone())
        key, created = open_incident(self.db, ALERT, "P2", " Triagem fictícia ", now=NOW)
        self.assertTrue(created)
        self.assertEqual(open_incident(self.db, ALERT, "P1", "Repetido", now=NOW), (key, False))
        item, = list_incidents(self.db, now=NOW)
        self.assertEqual((item.priority, item.status, item.due_at), ("P2", "open", "2030-01-01T04:00:00Z"))
        self.assertEqual(history(self.db, key), [("open", "2030-01-01T00:00:00Z", "Triagem fictícia")])
        self.assertEqual(next(iter_alerts(self.db))["status"], "novo")
        self.assertEqual(detect_alerts(self.db), (0, 0))
        self.assertEqual(len(list_incidents(self.db)), 1)

    def test_lifecycle_persists_escalation_and_resolution_after_due(self):
        key, _ = open_incident(self.db, ALERT, "P1", "Aberto para análise", now=NOW)
        advance_incident(self.db, key, "triage", "Validando evidências", now=NOW + timedelta(minutes=10))
        advance_incident(self.db, key, "escalated", "Encaminhamento simulado",
                         now=NOW + timedelta(minutes=45))
        item, = list_incidents(self.db, now=NOW)
        self.assertEqual(sla(item, now=NOW + timedelta(hours=1)), "No prazo")
        self.assertEqual(sla(item, now=NOW + timedelta(hours=1, seconds=1)), "Atrasado")
        advance_incident(self.db, key, "resolved", "Caso fictício verificado",
                         now=NOW + timedelta(minutes=62))
        item, = list_incidents(self.db)
        self.assertEqual(sla(item, now=NOW + timedelta(days=1)), "Encerrado em atraso")
        self.assertEqual([row[0] for row in history(self.db, key)],
                         ["open", "triage", "escalated", "resolved"])
        with self.assertRaisesRegex(ValueError, "invalid_transition"):
            advance_incident(self.db, key, "triage", "Não reabrir", now=NOW + timedelta(hours=2))
        self.assertEqual(len(history(self.db, key)), 4)

    def test_rejects_unknown_alert_blank_note_bad_time_and_invalid_transition(self):
        with self.assertRaisesRegex(ValueError, "unknown_alert"):
            open_incident(self.db, ("ausente", ALERT[1], 1), "P1", "Amostra", now=NOW)
        with self.assertRaisesRegex(ValueError, "invalid_note"):
            open_incident(self.db, ALERT, "P2", "  ", now=NOW)
        with self.assertRaisesRegex(ValueError, "invalid_priority"):
            open_incident(self.db, ALERT, "P0", "Amostra", now=NOW)
        with self.assertRaisesRegex(ValueError, "invalid_clock"):
            open_incident(self.db, ALERT, "P2", "Amostra", now=datetime(2030, 1, 1))
        self.assertEqual(list_incidents(self.db), [])
        key, _ = open_incident(self.db, ALERT, "P3", "Amostra", now=NOW)
        with self.assertRaisesRegex(ValueError, "invalid_transition"):
            advance_incident(self.db, key, "resolved", "Pula triagem", now=NOW)
        with self.assertRaisesRegex(ValueError, "invalid_clock"):
            advance_incident(self.db, key, "triage", "Relógio errado", now=NOW-timedelta(seconds=1))
        self.assertEqual(len(history(self.db, key)), 1)
        advance_incident(self.db, key, "triage", "Checando evidências", now=NOW)
        advance_incident(self.db, key, "false_positive", "Acesso reconhecido", now=NOW+timedelta(hours=1))
        item, = list_incidents(self.db)
        self.assertEqual((item.status, sla(item)), ("false_positive", "Encerrado no prazo"))
