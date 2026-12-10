"""Offline, fictional cases with an independently labeled target window."""
from dataclasses import dataclass

from cyberwatch.http_metrics import Window, analyze


@dataclass(frozen=True, slots=True)
class Challenge:
    name: str
    samples: tuple[tuple[int, int, int], ...]
    impact: bool
    explanation: str
    latency_goal_ms: int = 400

    def evidence(self) -> list[dict]:
        def windows(start, samples):
            return [
                Window(f"2025-01-01T10:{minute:02}:00Z", "GET", "/analytics", *metrics)
                for minute, metrics in enumerate(samples, start)
            ]

        baseline = windows(0, ((90, 0, 95), (100, 0, 101), (110, 1, 112)))
        return analyze(baseline, windows(3, self.samples))


CASES = (
    Challenge(
        "Cenário 1",
        ((105, 0, 110), (170, 3, 205), (245, 27, 790), (112, 1, 134)),
        True,
        "A equipe fictícia confirmou fila de processamento e falhas visíveis no minuto destacado.",
    ),
    Challenge(
        "Cenário 2",
        ((102, 1, 110), (210, 1, 130), (248, 2, 142), (118, 0, 126)),
        False,
        "A campanha fictícia trouxe mais acessos, mas o serviço permaneceu saudável.",
    ),
    Challenge(
        "Cenário 3",
        ((101, 1, 101), (130, 2, 130), (216, 0, 540), (125, 0, 118)),
        False,
        "Em uma operação interna fictícia, uma resposta mais lenta era esperada e não violou o objetivo "
        "de serviço da rota (p95 até 700 ms). Não houve falhas nem impacto confirmado.",
        latency_goal_ms=700,
    ),
    Challenge(
        "Cenário 4",
        ((98, 1, 112), (110, 1, 155), (120, 21, 810), (101, 2, 175)),
        True,
        "O banco do cenário fictício deixou de responder a tempo; usuários receberam erros mesmo sem pico de volume.",
    ),
)
FOCUS = 2


def rule_result(impact: bool, alerted: bool) -> str:
    return {
        (True, True): "Alerta correto",
        (False, False): "Sem alerta, corretamente",
        (False, True): "Falso alarme",
        (True, False): "Problema não sinalizado como sobrecarga",
    }[impact, alerted]


def chart_evidence(rows: list[dict], *, revealed: bool) -> list[dict]:
    if revealed:
        return rows
    # Suppress the ordinary alert diamonds before the player answers.
    return [dict(row, status="normal", sinais=[]) for row in rows]
