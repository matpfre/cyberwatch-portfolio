from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from cyberwatch.http_panel import read_demo
from cyberwatch.http_review import evidence_id, load_http_reviews, save_http_review
from cyberwatch.review import iter_reviews
from cyberwatch.storage import import_jsonl

ROOT = Path(__file__).resolve().parents[1]


class HTTPReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "review.sqlite"
        import_jsonl(ROOT / "fixtures/auth-demo.jsonl", self.db)
        rows = read_demo()
        self.alert = next(row for row in rows if row["status"] == "alerta_sobrecarga")
        self.normal = next(row for row in rows if row["status"] == "pico_sem_degradacao")

    def test_review_persists_and_does_not_modify_login_reviews(self):
        self.assertEqual(load_http_reviews(self.db), {})
        with closing(sqlite3.connect(self.db)) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_schema WHERE name='http_reviews'").fetchone())
        stored = save_http_review(self.db, self.alert, "revisado", "  Sobrecarga, causa indefinida.  ")
        self.assertEqual(stored[:2], ("revisado", "Sobrecarga, causa indefinida."))
        self.assertEqual(load_http_reviews(self.db)[evidence_id(self.alert)], stored)
        self.assertEqual(list(iter_reviews(self.db)), [])
        replacement = save_http_review(self.db, self.alert, "falso_positivo", "Amostra revisitada")
        self.assertEqual(load_http_reviews(self.db), {evidence_id(self.alert): replacement})

    def test_changed_evidence_does_not_inherit_review(self):
        original = self.alert
        self.assertEqual(evidence_id(original), evidence_id(dict(reversed(list(original.items())))))
        changed = original | {"p95_ms": 750}
        save_http_review(self.db, original, "revisado", "Para a primeira evidência")
        self.assertNotEqual(evidence_id(changed), evidence_id(original))
        self.assertNotIn(evidence_id(changed), load_http_reviews(self.db))

    def test_blocks_review_without_alert_or_note(self):
        self.assertIsNone(evidence_id(self.normal))
        for row, status, note, error in (
            (self.normal, "revisado", "Pico normal", "not_an_alert"),
            (self.alert, "revisado", "  ", "invalid_note"),
            (self.alert, "revisado", "a" * 501, "invalid_note"),
            (self.alert, "novo", "teste", "invalid_status"),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                save_http_review(self.db, row, status, note)
        self.assertEqual(load_http_reviews(self.db), {})

    def test_does_not_create_missing_or_unrelated_database(self):
        other = self.db.with_name("other.sqlite")
        with self.assertRaises(sqlite3.Error):
            save_http_review(other, self.alert, "revisado", "teste")
        self.assertFalse(other.exists())
        with closing(sqlite3.connect(other)):
            pass
        with self.assertRaises(sqlite3.Error):
            save_http_review(other, self.alert, "revisado", "teste")
        with closing(sqlite3.connect(other)) as db:
            self.assertEqual(db.execute("SELECT name FROM sqlite_schema").fetchall(), [])
