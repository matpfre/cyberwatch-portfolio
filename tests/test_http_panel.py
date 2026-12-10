from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cyberwatch.http_panel import by_route, draw_charts, read_demo, time_offsets, window_details


class RecordingCanvas:
    def __init__(self):
        self.ops = []

    def winfo_width(self):
        return 920

    def winfo_height(self):
        return 390

    def delete(self, tag):
        self.ops.clear()

    def __getattr__(self, name):
        if not name.startswith("create_"):
            raise AttributeError(name)

        def record(*coords, **options):
            self.ops.append((name, coords, options))
        return record


class HTTPChartTests(unittest.TestCase):
    def setUp(self):
        self.routes = by_route(read_demo())
        self.analytics = self.routes["GET /analytics"]

    def test_bundled_samples_match_cli_fixtures(self):
        bundled = files("cyberwatch").joinpath("data")
        fixtures = Path(__file__).resolve().parents[1] / "fixtures"
        for name in ("http-baseline.jsonl", "http-demo.jsonl"):
            with self.subTest(name=name):
                self.assertEqual(bundled.joinpath(name).read_bytes(), (fixtures / name).read_bytes())

    def test_demo_reuses_cli_rule_and_shows_selected_evidence(self):
        self.assertEqual(list(self.routes), ["GET /analytics", "GET /sales"])
        peak, evidence = window_details(self.analytics[1])
        self.assertIn("230 requisições", peak)
        self.assertIn("Pico sem degradação", peak)
        self.assertEqual(evidence, "Sinais: volume elevado")
        alert, evidence = window_details(self.analytics[2])
        self.assertIn("10% de erros 5xx", alert)
        self.assertIn("p95 760 ms", alert)
        self.assertIn("taxa de erros 5xx elevada", evidence)
        self.assertIn("latência p95 elevada", evidence)

    def test_three_aligned_scales_baseline_and_alert_markers(self):
        canvas = RecordingCanvas()
        xs = draw_charts(canvas, self.analytics, 2)
        self.assertEqual(xs, sorted(xs))
        self.assertEqual(len(xs), 4)
        polygons = [c for name, c, _ in canvas.ops if name == "create_polygon"]
        self.assertEqual(len(polygons), 3)
        self.assertTrue(all(c[0] == xs[2] for c in polygons))
        baseline = [c for name, c, kw in canvas.ops if name == "create_line" and kw.get("dash") == (5, 4)]
        self.assertEqual(len(baseline), 1)
        self.assertEqual(baseline[0][1], baseline[0][3])
        texts = [kw["text"] for name, _, kw in canvas.ops if name == "create_text"]
        self.assertTrue({"Volume", "Latência p95", "Erros 5xx", "10:05"} <= set(texts))

    def test_single_window_empty_and_gaps(self):
        canvas = RecordingCanvas()
        sales = self.routes["GET /sales"]
        self.assertEqual(len(draw_charts(canvas, sales, 0)), 1)
        self.assertEqual(draw_charts(canvas, [], 0), [])
        self.assertEqual(time_offsets([self.analytics[0], self.analytics[2]]), [0, 2])
        draw_charts(canvas, [self.analytics[0], self.analytics[2]], 1)
        self.assertFalse(any(kw.get("width") == 2 for _, _, kw in canvas.ops))

    def test_missing_demo_can_be_handled_without_creating_files(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            from cyberwatch.ingest import InputError

            with self.assertRaises(InputError):
                read_demo(root)
            self.assertFalse(list(root.iterdir()))
