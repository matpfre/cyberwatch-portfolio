import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from cyberwatch.cli import doctor

ROOT = Path(__file__).resolve().parents[1]


class FoundationTests(unittest.TestCase):
    def run_cli(self, *args, cwd=ROOT, env=None):
        return subprocess.run(
            [sys.executable, "-m", "cyberwatch", *args],
            cwd=cwd,
            env=dict(env or os.environ, PYTHONUTF8="1"),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
            check=False,
        )

    def test_doctor_in_process(self):
        result = doctor()
        self.assertTrue(result["python_ok"])
        self.assertTrue(result["sqlite_ok"])

    def test_doctor_exit_and_json(self):
        proc = self.run_cli("doctor", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)
        self.assertTrue(result["python_ok"])
        self.assertTrue(result["sqlite_ok"])
        self.assertRegex(result["sqlite"], r"^\d+\.\d+\.\d+")

    def test_doctor_text(self):
        proc = self.run_cli("doctor")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("SQLite", proc.stdout)
        self.assertIn("OK", proc.stdout)

    def test_doctor_does_not_create_database(self):
        with tempfile.TemporaryDirectory() as folder:
            env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
            proc = self.run_cli("doctor", cwd=folder, env=env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_invalid_subcommand(self):
        self.assertEqual(self.run_cli("nonexistent").returncode, 2)

    def test_no_later_phase_subcommands(self):
        for pending in ("detect", "alerts"):
            with self.subTest(command=pending):
                self.assertEqual(self.run_cli(pending).returncode, 2)

    def test_old_python_reported(self):
        with patch("cyberwatch.cli.sys.version_info", (3, 11, 0)):
            self.assertFalse(doctor()["python_ok"])

    def test_sqlite_failure_reported(self):
        from sqlite3 import OperationalError

        with patch("sqlite3.connect", side_effect=OperationalError):
            self.assertFalse(doctor()["sqlite_ok"])

    def test_project_layout(self):
        files = ("AGENTS.md", "DEMO.md", "LICENSE", "PLANEJAMENTO.md",
                 "README.md", "README.en.md", "TESTES.md", ".github/workflows/ci.yml",
                 "pyproject.toml", "fixtures/auth-demo.jsonl")
        for file in files:
            with self.subTest(file=file):
                self.assertTrue((ROOT / file).is_file())

    def test_synthetic_fixture_matches_contract(self):
        raw = (ROOT / "fixtures/auth-demo.jsonl").read_bytes()
        self.assertLessEqual(len(raw), 2 * 1024 * 1024)
        lines = raw.splitlines()
        self.assertEqual(len(lines), 10)
        self.assertTrue(all(0 < len(line) <= 4096 for line in lines))
        events = [json.loads(line.decode("utf-8")) for line in lines]
        self.assertEqual(len({row["event_id"] for row in events}), len(events))
        for row in events:
            self.assertEqual(set(row), {"event_id", "timestamp", "principal", "source", "outcome"})
            for key in ("event_id", "principal", "source"):
                self.assertTrue(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", row[key]))
            self.assertTrue(row["principal"].startswith("demo-"))
            self.assertTrue(row["source"].startswith("demo-"))
            self.assertRegex(row["timestamp"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
            datetime.strptime(row["timestamp"], "%Y-%m-%dT%H:%M:%SZ")
            self.assertIn(row["outcome"], {"success", "failure"})
