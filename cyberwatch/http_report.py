"""Markdown reports for previously saved reviews of synthetic HTTP alerts."""
from pathlib import Path

from cyberwatch.http_review import evidence_id
from cyberwatch.review import STATUSES


_SIGNAL = {
    "volume_elevado": "volume elevado",
    "taxa_5xx_elevada": "taxa de erros 5xx elevada",
    "p95_elevado": "latência p95 elevada",
}


def _num(value):
    return "n/d" if value is None else f"{value:g}".replace(".", ",")


def _metrics(row):
    pct = _num(row["error_percent"])
    pct = pct if pct == "n/d" else pct + "%"
    latency = f'{_num(row["p95_ms"])} ms' if row["requests"] else "n/d"
    return (f'{row["requests"]} requisições · {row["errors_5xx"]} respostas 5xx '
            f'({pct}) · p95 {latency}')


def build_http_report(row: dict, prior: dict | None, review: tuple[str, str, str]) -> str:
    """Render the alert and its saved triage, without network or database writes."""
    key = evidence_id(row)
    if key is None:
        raise ValueError("not_an_alert")
    if prior is not None and (
        (prior["method"], prior["route"]) != (row["method"], row["route"])
        or prior["start_utc"] >= row["start_utc"]
    ):
        raise ValueError("invalid_prior_window")
    status, note, reviewed_at = review
    if status not in STATUSES or not note.strip():
        raise ValueError("missing_review")
    note_block = "\n".join(
        "    " + "".join(ch if ch.isprintable() or ch == "\t" else "�" for ch in line)
        for line in note.splitlines()
    )
    previous = (f'`{prior["start_utc"]}`: {_metrics(prior)}'
                if prior is not None else "Não disponível para esta rota.")
    signals = ", ".join(_SIGNAL[signal] for signal in row["sinais"])
    return (
        "# CyberWatch | Relatório de triagem HTTP\n\n"
        "**Demonstração com métricas fictícias.** O alerta indica sinais de sobrecarga; "
        "não identifica a causa nem comprova um ataque.\n\n"
        "## Evidências\n\n"
        f'- **Rota:** `{row["method"]} {row["route"]}`\n'
        f'- **Janela em UTC:** `{row["start_utc"]}`\n'
        f'- **Métricas:** {_metrics(row)}\n'
        f'- **Volume de referência:** {_num(row["baseline_requests_median"])} req/min (mediana da rota)\n'
        f'- **Por que sinalizou:** {signals}.\n'
        f'- **Janela anterior disponível:** {previous}\n'
        f'- **ID da evidência:** `{key}`\n\n'
        "## Revisão manual\n\n"
        f"- **Classificação:** {STATUSES[status]}\n"
        f"- **Registro em UTC:** `{reviewed_at}`\n\n"
        "**Nota salva:**\n\n"
        f"{note_block}\n"
    )


def write_http_report(path: Path, report: str) -> None:
    """Save locally without overwriting an existing file."""
    with path.open("x", encoding="utf-8", newline="\n") as output:
        output.write(report)
