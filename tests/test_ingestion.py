import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from cyberwatch.ingest import InputError, MAX_FILE, MAX_LINE, read_jsonl
from cyberwatch.storage import import_jsonl, iter_events

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "auth-demo.jsonl"


def row(event_id="evt-999", **overrides):
    event = dict(event_id=event_id, timestamp="2026-01-01T00:00:00Z",
                 principal="demo-a", source="demo-lab", outcome="success")
    event.update(overrides)
    return json.dumps(event).encode()


class IngestionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.file = self.root / "demo.jsonl"
        self.db = self.root / "demo file #1.sqlite"

    def write(self, *lines):
        self.file.write_bytes(b"\n".join(lines) + b"\n")

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "cyberwatch", *map(str, args)], cwd=ROOT,
            env=dict(os.environ, PYTHONUTF8="1"), encoding="utf-8",
            capture_output=True, timeout=10, check=False,
        )

    def test_fixture_and_idempotence(self):
        first = import_jsonl(FIXTURE, self.db)
        second = import_jsonl(FIXTURE, self.db)
        self.assertEqual((first.inserted, first.repeated, first.invalid), (10, 0, 0))
        self.assertEqual((second.inserted, second.repeated, second.invalid), (0, 10, 0))
        self.assertEqual(len(list(iter_events(self.db))), 10)

    def test_rows_and_error_codes(self):
        self.write(
            row(), b'{"private":', b'{"outcome":"x","outcome":"y"}',
            row(timestamp="2026-02-30T10:00:00Z"),
            row(timestamp="2026-01-01T10:00:00+00:00"),
            row(timestamp="2026-01-01T10:00:00.100Z"),
            row(extra="private"), row(principal="bad label"), row(outcome="other"),
            row(source=123), b"   ", b"\xff", b"[]", b'{"foo":NaN}',
        )
        result = import_jsonl(self.file, self.db)
        self.assertEqual((result.inserted, result.repeated, result.invalid), (1, 0, 13))
        self.assertEqual(
            [error.code for error in result.errors],
            ["invalid_json", "duplicate_key", "invalid_timestamp", "invalid_timestamp",
             "invalid_timestamp", "invalid_fields", "invalid_label", "invalid_outcome",
             "invalid_type", "empty_line", "invalid_utf8", "invalid_fields", "invalid_json"],
        )
        self.assertEqual([error.line for error in result.errors], list(range(2, 15)))

    def test_conflict_never_overwrites(self):
        self.write(row(), row(), row(source="demo-other"))
        stats = import_jsonl(self.file, self.db)
        self.assertEqual((stats.inserted, stats.repeated, stats.invalid), (1, 1, 1))
        self.assertEqual((stats.errors[0].line, stats.errors[0].code), (3, "id_conflict"))
        self.assertEqual(list(iter_events(self.db))[0][3], "demo-lab")
        self.write(row(outcome="failure"))
        self.assertEqual(import_jsonl(self.file, self.db).invalid, 1)
        self.assertEqual(list(iter_events(self.db))[0][-1], "success")

    def test_order_independent_of_import_order(self):
        self.write(row("evt-c"), row("evt-b", timestamp="2026-01-02T00:00:00Z"), row("evt-a"))
        import_jsonl(self.file, self.db)
        self.assertEqual([r[0] for r in iter_events(self.db)], ["evt-a", "evt-c", "evt-b"])

    def test_oversized_line_is_fatal(self):
        self.write(row(), b" " * (MAX_LINE + 1))
        with self.assertRaisesRegex(InputError, "line_too_large"):
            import_jsonl(self.file, self.db)
        self.assertFalse(self.db.exists())

    def test_file_limit_is_fatal(self):
        self.file.write_bytes((b" " * MAX_LINE + b"\n") * (MAX_FILE // MAX_LINE + 1))
        with self.assertRaisesRegex(InputError, "file_too_large"):
            import_jsonl(self.file, self.db)
        self.assertFalse(self.db.exists())

    def test_crlf_and_final_line_without_newline(self):
        self.file.write_bytes(row("evt-one").ljust(MAX_LINE) + b"\r\n" + row("evt-two"))
        self.assertEqual(len(read_jsonl(self.file).events), 2)

    def test_io_error_does_not_touch_existing_db(self):
        self.write(row())
        import_jsonl(self.file, self.db)
        before = self.db.read_bytes()
        self.file.unlink()
        with self.assertRaisesRegex(InputError, "input_not_regular_file"):
            import_jsonl(self.file, self.db)
        with patch("cyberwatch.storage.read_jsonl", side_effect=OSError("private path")):
            with self.assertRaises(OSError):
                import_jsonl(self.file, self.db)
        self.assertEqual(before, self.db.read_bytes())

    def test_sql_error_rolls_back_earlier_rows(self):
        self.write(row())
        import_jsonl(self.file, self.db)
        before = list(iter_events(self.db))
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("""
                CREATE TRIGGER reject_demo BEFORE INSERT ON events
                WHEN NEW.event_id = 'evt-deny'
                BEGIN SELECT RAISE(ABORT, 'injected test failure'); END
            """)
        self.write(row("evt-new"), row("evt-deny"))
        with self.assertRaises(sqlite3.Error):
            import_jsonl(self.file, self.db)
        self.assertEqual(before, list(iter_events(self.db)))

    def test_same_input_and_db_is_rejected_without_changing_input(self):
        self.write(row())
        before = self.file.read_bytes()
        with self.assertRaisesRegex(InputError, "input_equals_database"):
            import_jsonl(self.file, self.file)
        self.assertEqual(before, self.file.read_bytes())

    def test_list_missing_database_does_not_create_file(self):
        proc = self.cli("events", "--db", self.db)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("database_error", proc.stderr)
        self.assertFalse(self.db.exists())

    def test_cli_partial_import_sanitizes_errors_and_lists(self):
        self.write(row(), row(principal="sensitive test content"))
        proc = self.cli("import", "--db", self.db, self.file)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Inseridas: 1 | Repetidas: 0 | Inválidas: 1", proc.stdout)
        self.assertEqual(proc.stderr.strip(), "Linha 2: invalid_label")
        self.assertNotIn("sensitive", proc.stdout + proc.stderr)
        read = self.cli("events", "--db", self.db)
        self.assertEqual(read.returncode, 0, read.stderr)
        self.assertEqual(read.stdout.splitlines(), [
            "evt-999\t2026-01-01T00:00:00Z\tdemo-a\tdemo-lab\tsuccess",
        ])
