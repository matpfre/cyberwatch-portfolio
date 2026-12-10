from datetime import UTC, datetime, timedelta
from pathlib import Path
import tempfile
import unittest

from cyberwatch.incident_metrics import first_triage_times, summarize
from cyberwatch.incidents import Incident, advance_incident, open_incident
from cyberwatch.storage import detect_alerts, import_jsonl

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/auth-demo.jsonl"
KEY = ("evt-004", "falhas-seguidas-de-sucesso", 1)
NOW = datetime(2030, 1, 1, 4, tzinfo=UTC)


class QueueMetricsTests(unittest.TestCase):
    def test_empty_unknown_denominators_are_not_zero(self):
        empty = summarize([], {}, now=NOW)
        self.assertEqual((empty.total, empty.opened, empty.overdue), (0, 0, 0))
        self.assertIsNone(empty.sla_percent)
        self.assertIsNone(empty.median_triage_seconds)

    def test_only_closed_tickets_in_sla_and_median_only_for_triaged(self):
        def case(key, end):
            return Incident(key, f"demo-{key}", "demo", 1, "P2",
                            "resolved" if end else "open",
                            "2030-01-01T00:00:00Z", "2030-01-01T04:00:00Z", end)
        tickets = [case(1, "2030-01-01T04:00:00Z"), case(2, "2030-01-01T04:01:00Z"), case(3, None)]
        values = {1: "2030-01-01T00:01:00Z", 2: "2030-01-01T00:03:00Z"}
        minute = NOW + timedelta(minutes=1)
        m = summarize(tickets, values, now=minute)
        self.assertEqual((m.total, m.opened, m.overdue, m.closed), (3, 1, 1, 2))
        self.assertEqual((m.sla_percent, m.triaged, m.median_triage_seconds), (50.0, 2, 120))
        self.assertEqual(summarize(tickets, values, now=NOW).overdue, 0)

    def test_first_triage_survives_escalation_and_return_to_triage(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "queue.sqlite"
            import_jsonl(FIXTURE, db)
            detect_alerts(db)
            self.assertEqual(first_triage_times(db), {})
            ticket, _ = open_incident(db, KEY, "P2", "Abertura", now=NOW)
            advance_incident(db, ticket, "triage", "Primeira revisão",
                             now=NOW+timedelta(minutes=1))
            advance_incident(db, ticket, "escalated", "Escalado", now=NOW+timedelta(minutes=2))
            advance_incident(db, ticket, "triage", "Nova revisão", now=NOW+timedelta(minutes=3))
            self.assertEqual(first_triage_times(db), {ticket: "2030-01-01T04:01:00Z"})
