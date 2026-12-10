import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from cyberwatch.storage import detect_alerts, import_jsonl, iter_alerts
from evaluation.run import evaluate, run

ROOT = Path(__file__).resolve().parents[1]


def row(eid, clock, outcome="failure", principal="demo-a", source="demo-lab"):
    return json.dumps(dict(event_id=eid, timestamp=f"2026-01-01T{clock}Z",
                           principal=principal, source=source, outcome=outcome))


class DetectionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "a # demo.sqlite"
        self.fixture = Path(folder.name) / "events.jsonl"

    def load(self, *rows):
        self.fixture.write_text("\n".join(rows) + "\n", encoding="utf-8")
        self.assertEqual(import_jsonl(self.fixture, self.db).invalid, 0)

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "cyberwatch", *map(str, args)], cwd=ROOT,
            env=dict(os.environ, PYTHONUTF8="1"), encoding="utf-8",
            capture_output=True, timeout=10, check=False,
        )

    def test_fixture_cli_and_idempotence(self):
        self.assertEqual(self.cli("import", "--db", self.db, ROOT / "fixtures/auth-demo.jsonl").returncode, 0)
        before = self.cli("alerts", "--db", self.db)
        self.assertEqual((before.returncode, before.stdout), (0, ""))
        first = self.cli("detect", "--db", self.db)
        second = self.cli("detect", "--db", self.db)
        self.assertEqual((first.returncode, second.returncode), (0, 0))
        self.assertIn("Alertas novos: 1", first.stdout)
        self.assertIn("Alertas novos: 0", second.stdout)
        listing = self.cli("alerts", "--db", self.db)
        self.assertEqual(listing.returncode, 0)
        self.assertEqual(len(listing.stdout.splitlines()), 1)
        self.assertEqual(json.loads(listing.stdout), {
            "failure_ids": ["evt-001", "evt-002", "evt-003"], "principal": "demo-a",
            "rule": "falhas-seguidas-de-sucesso", "severity": "media", "source": "demo-desk",
            "status": "novo", "success_id": "evt-004", "timestamp": "2026-01-01T10:04:00Z",
            "version": 1, "window_seconds": 300,
        })

    def test_exact_time_boundaries_and_shuffled_import(self):
        self.load(row("ok", "10:05:01", "success"), row("later", "10:05:02"),
                  row("a-same-second", "10:05:01"), row("last", "10:05:00"),
                  row("old", "10:00:00"), row("edge", "10:00:01"), row("middle", "10:01:00"))
        self.assertEqual(detect_alerts(self.db), (1, 0))
        self.assertEqual(list(iter_alerts(self.db))[0]["failure_ids"], ["edge", "middle", "last"])

    def test_distinct_sources_principals_and_same_second_do_not_combine(self):
        self.load(row("one", "10:01:00"), row("two", "10:02:00"),
                  row("different-source", "10:03:00", source="demo-alt"),
                  row("different-principal", "10:03:00", principal="demo-b"),
                  row("a-at-success", "10:04:00"), row("z-success", "10:04:00", "success"))
        self.assertEqual(detect_alerts(self.db), (0, 0))
        self.assertEqual(list(iter_alerts(self.db)), [])

    def test_success_does_not_add_or_reset_window_and_results_ordered(self):
        self.load(row("first", "10:01:00"), row("two-b", "10:02:00"), row("two-a", "10:02:00"),
                  row("ok-b", "10:03:00", "success"), row("ok-a", "10:03:00", "success"),
                  row("too-late", "10:08:00", "success"))
        self.assertEqual(detect_alerts(self.db), (2, 0))
        alerts = list(iter_alerts(self.db))
        self.assertEqual([a["success_id"] for a in alerts], ["ok-a", "ok-b"])
        self.assertTrue(all(a["failure_ids"] == ["first", "two-a", "two-b"] for a in alerts))

    def test_late_import_refreshes_evidence_without_new_alert(self):
        self.load(row("one", "10:01:00"), row("two", "10:02:00"), row("three", "10:03:00"),
                  row("ok", "10:04:00", "success"))
        self.assertEqual(detect_alerts(self.db), (1, 0))
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("UPDATE alerts SET status = 'revisado'")
        self.load(row("late", "10:00:00"))
        self.assertEqual(detect_alerts(self.db), (0, 1))
        self.assertEqual(detect_alerts(self.db), (0, 0))
        alert, = iter_alerts(self.db)
        self.assertEqual(alert["status"], "revisado")
        self.assertEqual(alert["failure_ids"], ["late", "one", "two", "three"])

    def test_missing_database_not_created(self):
        for command in ("detect", "alerts"):
            with self.subTest(command=command):
                r = self.cli(command, "--db", self.db)
                self.assertEqual((r.returncode, r.stdout, r.stderr.strip()), (1, "", "Erro: database_error"))
                self.assertFalse(self.db.exists())

    def test_failed_write_rolls_back_batch(self):
        self.load(row("one", "10:01:00"), row("two", "10:02:00"), row("three", "10:03:00"))
        detect_alerts(self.db)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("""
                CREATE TRIGGER synthetic_rollback BEFORE INSERT ON alerts
                WHEN NEW.success_id = 'ok-two'
                BEGIN SELECT RAISE(ABORT, 'synthetic test failure'); END
            """)
        self.load(row("ok-one", "10:04:00", "success"), row("ok-two", "10:05:00", "success"))
        with self.assertRaises(sqlite3.Error):
            detect_alerts(self.db)
        self.assertEqual(list(iter_alerts(self.db)), [])

    def test_empty_event_table_and_existing_db_without_schema(self):
        with closing(sqlite3.connect(self.db)):
            pass
        for command in ("detect", "alerts"):
            self.assertEqual(self.cli(command, "--db", self.db).returncode, 1)
        self.fixture.write_text("bad\n", encoding="utf-8")
        self.assertEqual(import_jsonl(self.fixture, self.db).invalid, 1)
        self.assertEqual(detect_alerts(self.db), (0, 0))
        self.assertEqual(list(iter_alerts(self.db)), [])


class EvaluationTests(unittest.TestCase):
    def test_held_out_fixture(self):
        result = run()
        self.assertEqual([result[key] for key in ("TP", "FP", "TN", "FN")], [2, 1, 3, 2])
        self.assertAlmostEqual(result["precisao"], 2 / 3)
        self.assertAlmostEqual(result["revocacao"], 0.5)
        self.assertEqual(result["cenarios"]["eval-b-ok"], "FP")
        self.assertEqual(result["cenarios"]["eval-c-ok"], "FN")

    def test_undefined_metrics(self):
        result = evaluate({"clean": False}, set())
        self.assertIsNone(result["precisao"])
        self.assertIsNone(result["revocacao"])

    def test_unlabeled_detection_fails(self):
        with self.assertRaisesRegex(ValueError, "unlabeled_detection"):
            evaluate({}, {"unexpected"})
