import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from cyberwatch.events import InvalidEvent
from cyberwatch.http_metrics import analyze, parse_window, read_windows
from cyberwatch.ingest import InputError

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "fixtures/http-baseline.jsonl"
DEMO = ROOT / "fixtures/http-demo.jsonl"


def window(minute=0, **changes):
    values = dict(start_utc=f"2026-01-01T10:{minute:02d}:00Z", method="GET",
                  route="/analytics", requests=100, errors_5xx=1, p95_ms=90)
    return json.dumps(values | changes).encode()


class HTTPTests(unittest.TestCase):
    def test_demo_separates_peak_and_overload(self):
        rows = analyze(read_windows(BASE, "baseline"), read_windows(DEMO, "observations"))
        self.assertEqual([r["status"] for r in rows], [
            "normal", "pico_sem_degradacao", "alerta_sobrecarga", "normal", "degradacao_sem_pico",
        ])
        alert = rows[2]
        self.assertEqual((alert["route"], alert["requests"], alert["error_percent"], alert["p95_ms"]),
                         ("/analytics", 240, 10.0, 760))

    def test_rule_inclusive_threshold_and_insufficient_baseline(self):
        windows = [parse_window(window(i)) for i in range(3)]
        at_threshold = parse_window(window(3, requests=200, errors_5xx=10, p95_ms=499))
        latency_only = parse_window(window(4, requests=200, errors_5xx=0, p95_ms=500))
        no_history = parse_window(window(5, method="POST", route="/sales"))
        rows = analyze(windows[::-1], [no_history, latency_only, at_threshold])
        self.assertEqual([r["status"] for r in rows],
                         ["alerta_sobrecarga", "alerta_sobrecarga", "baseline_insuficiente"])
        self.assertEqual(rows[0]["sinais"], ["volume_elevado", "taxa_5xx_elevada"])
        self.assertEqual(rows[1]["sinais"], ["volume_elevado", "p95_elevado"])
        self.assertEqual(analyze(windows[:2], [at_threshold])[0]["status"], "baseline_insuficiente")

    def test_no_data_leakage_and_zero_volume(self):
        windows = [parse_window(window(i)) for i in range(3)]
        with self.assertRaisesRegex(InputError, "baseline_not_before_observation"):
            analyze(windows, [windows[-1]])
        zero = parse_window(window(3, requests=0, errors_5xx=0, p95_ms=0))
        self.assertIsNone(analyze(windows, [zero])[0]["error_percent"])

    def test_rejects_identifiers_urls_and_malformed_metrics(self):
        for fields in ({"token": "sample"}, {"route": "/sales?customer=example"},
                       {"errors_5xx": 101}, {"start_utc": "2026-01-01T10:00:59Z"},
                       {"requests": True}, {"p95_ms": -1}, {"route": "https://example.invalid"},
                       {"start_utc": "2026-02-30T10:00:00Z"}):
            with self.subTest(fields=fields), self.assertRaises(InvalidEvent):
                parse_window(window(**fields))

    def test_duplicate_rows_and_bounded_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "metrics.jsonl"
            path.write_bytes(window() + b"\r\n" + window())
            with self.assertRaisesRegex(InputError, "observations_line_2: duplicate_window"):
                read_windows(path, "observations")
            path.write_bytes(b"x" * 4097 + b"\n")
            with self.assertRaisesRegex(InputError, "line_too_large"):
                read_windows(path, "observations")

    def test_cli_real_entrypoint_and_no_partial_report_on_error(self):
        def cli(path):
            return subprocess.run([sys.executable, "-m", "cyberwatch", "http",
                                   "--baseline", str(BASE), str(path)], cwd=ROOT, capture_output=True,
                                  encoding="utf-8", timeout=10)
        ok = cli(DEMO)
        self.assertEqual(ok.returncode, 0)
        self.assertEqual(len(ok.stdout.splitlines()), 5)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "invalid.jsonl"
            path.write_bytes(window(3) + b"\n private-raw-text")
            bad = cli(path)
            self.assertEqual((bad.returncode, bad.stdout), (1, ""))
            self.assertIn("observations_line_2: invalid_json", bad.stderr)
            self.assertNotIn("private-raw-text", bad.stderr)
