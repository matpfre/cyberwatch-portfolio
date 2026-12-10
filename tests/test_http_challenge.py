from unittest import TestCase

from cyberwatch.http_challenge import CASES, FOCUS, chart_evidence, rule_result


class ChallengeTests(TestCase):
    def test_scenarios_capture_all_four_outcomes_of_same_http_rule(self):
        self.assertEqual(
            [rule_result(case.impact, case.evidence()[FOCUS]["status"] == "alerta_sobrecarga") for case in CASES],
            ["Alerta correto", "Sem alerta, corretamente", "Falso alarme", "Problema não sinalizado como sobrecarga"],
        )

    def test_blind_graph_keeps_evidence_without_leaking_rule_status(self):
        rows = CASES[0].evidence()
        masked = chart_evidence(rows, revealed=False)
        self.assertTrue(all(row["status"] == "normal" and not row["sinais"] for row in masked))
        for before, after in zip(rows, masked, strict=True):
            self.assertEqual({k: v for k, v in before.items() if k not in {"status", "sinais"}},
                             {k: v for k, v in after.items() if k not in {"status", "sinais"}})
        self.assertEqual(rows[FOCUS]["status"], "alerta_sobrecarga")
        self.assertEqual(chart_evidence(rows, revealed=True), rows)
