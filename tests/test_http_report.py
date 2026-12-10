import tempfile
import unittest
from pathlib import Path

from cyberwatch.http_panel import by_route, read_demo
from cyberwatch.http_report import build_http_report, write_http_report


class HTTPReportTests(unittest.TestCase):
    def setUp(self):
        self.rows = by_route(read_demo())
        self.prior, self.alert = self.rows["GET /analytics"][1:3]
        self.review = ("revisado", "Checar banco.\n# nota literal", "2026-01-01T10:15:00Z")

    def test_saved_review_and_evidence(self):
        report = build_http_report(self.alert, self.prior, self.review)
        for value in ("10:05:00Z", "240 requisições", "24 respostas 5xx (10%)", "760 ms", "10:04:00Z",
                      "230 requisições", "125 ms", "100 req/min", "Revisado", "não identifica a causa"):
            self.assertIn(value, report)
        self.assertIn("\n    Checar banco.\n    # nota literal\n", report)

    def test_rejects_non_alert_or_unrelated_comparison(self):
        with self.assertRaisesRegex(ValueError, "not_an_alert"):
            build_http_report(self.prior, None, self.review)
        with self.assertRaisesRegex(ValueError, "invalid_prior_window"):
            build_http_report(self.alert, self.rows["GET /sales"][0], self.review)
        with self.assertRaisesRegex(ValueError, "missing_review"):
            build_http_report(self.alert, self.prior, ("revisado", "", self.review[2]))

    def test_missing_prior_and_no_overwrite(self):
        report = build_http_report(self.alert, None, self.review)
        self.assertIn("Não disponível para esta rota.", report)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "relatório.md"
            write_http_report(path, report)
            with self.assertRaises(FileExistsError):
                write_http_report(path, "outro")
            self.assertEqual(path.read_text(encoding="utf-8"), report)
