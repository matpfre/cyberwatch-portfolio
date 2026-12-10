from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from cyberwatch.soc_case import DEMO_KEY, Access, correlate_access, timeline
from cyberwatch.storage import detect_alerts, import_jsonl

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/auth-demo.jsonl"


class TimelineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "demo.sqlite"
        import_jsonl(FIXTURE, self.db)

    def test_joins_only_the_real_demo_alert_and_present_evidence(self):
        self.assertEqual(timeline(self.db, DEMO_KEY), [])
        detect_alerts(self.db)
        rows = timeline(self.db, DEMO_KEY)
        self.assertEqual([x.id for x in rows],
                         ["evt-001", "evt-002", "evt-003", "evt-004", "res-01", "res-03"])
        self.assertEqual([x.stream for x in rows[-2:]], ["Acesso a recurso", "Acesso a recurso"])
        self.assertEqual(timeline(self.db, ("evt-005", DEMO_KEY[1], DEMO_KEY[2])), [])
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("UPDATE events SET source='other' WHERE event_id='evt-004'")
        self.assertEqual(timeline(self.db, DEMO_KEY), [])

    def test_ten_minute_boundary_and_wrong_source(self):
        def event(key, stamp, source="demo"):
            return Access(key, f"2026-01-01T{stamp}Z", "demo-account", source, "Ficha", "Permitido")
        matches = correlate_access("2026-01-01T10:04:00Z", "demo-account", "demo", (
            event("before", "10:03:59"), event("first", "10:04:00"),
            event("last", "10:13:59"), event("outside", "10:14:00"),
            event("other-source", "10:05:00", "other"),
        ))
        self.assertEqual([row.id for row in matches], ["first", "last"])
