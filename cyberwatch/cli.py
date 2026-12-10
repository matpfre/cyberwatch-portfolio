"""CLI for the local CyberWatch lab."""
import argparse
import json
import sys
from contextlib import closing
from pathlib import Path

from cyberwatch.ingest import InputError


def doctor() -> dict[str, str | bool | None]:
    """Check compatibility and verify SQLite without writing a file."""
    result: dict[str, str | bool | None] = {
        "python": ".".join(str(part) for part in sys.version_info[:3]),
        "python_ok": sys.version_info >= (3, 12),
        "sqlite": None,
        "sqlite_ok": False,
    }
    try:
        import sqlite3
    except ImportError:
        return result

    result["sqlite"] = sqlite3.sqlite_version
    try:
        with closing(sqlite3.connect(":memory:")) as connection:
            result["sqlite_ok"] = connection.execute("SELECT 1").fetchone() == (1,)
    except sqlite3.Error:
        pass
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CyberWatch: monitoramento defensivo local")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("doctor", help="Verifica Python e SQLite")
    check.add_argument("--json", action="store_true", help="Imprime o resultado em JSON")
    load = commands.add_parser("import", help="Importa eventos sintéticos de um JSONL local")
    load.add_argument("--db", type=Path, required=True, help="Arquivo SQLite de destino")
    load.add_argument("source", type=Path, help="Arquivo JSONL sintético")
    listing = commands.add_parser("events", help="Lista os eventos em ordem cronológica")
    listing.add_argument("--db", type=Path, required=True, help="Arquivo SQLite existente")
    for name, help_text in (
        ("detect", "Detecta padrões em eventos sintéticos já importados"),
        ("alerts", "Lista a evidência de alertas em JSONL"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--db", type=Path, required=True, help="Arquivo SQLite existente")
    panel = commands.add_parser("panel", help="Abre o painel offline de revisão manual")
    panel.add_argument("--db", type=Path, required=True, help="Arquivo SQLite existente")
    http = commands.add_parser("http", help="Avalia métricas HTTP sintéticas sem usar rede")
    http.add_argument("--baseline", type=Path, required=True, help="Janelas fictícias históricas")
    http.add_argument("observations", type=Path, help="Janelas fictícias a analisar")
    args = parser.parse_args(argv)
    if args.command == "http":
        from cyberwatch.http_metrics import analyze, read_windows

        try:
            rows = analyze(read_windows(args.baseline, "baseline"),
                           read_windows(args.observations, "observations"))
        except InputError as exc:
            print(f"Erro: {exc}", file=sys.stderr)
            return 1
        except OSError:
            print("Erro: io_error", file=sys.stderr)
            return 1
        for row in rows:
            print(json.dumps(row, sort_keys=True))
        return 0
    if args.command == "panel":
        from cyberwatch.panel import launch

        return launch(args.db)
    if args.command != "doctor":
        return _events_command(args)

    result = doctor()
    if args.json:
        print(json.dumps(result, sort_keys=True))
    else:
        python_status = "OK" if result["python_ok"] else "requer Python 3.12+"
        sqlite_status = "OK em memória" if result["sqlite_ok"] else "teste em memória falhou"
        print(f"Python {result['python']}: {python_status}")
        print(f"SQLite {result['sqlite'] or 'indisponível'}: {sqlite_status}")
    return 0 if result["python_ok"] and result["sqlite_ok"] else 1

def _events_command(args: argparse.Namespace) -> int:
    try:
        import sqlite3
    except ImportError:
        print("Erro: sqlite_unavailable", file=sys.stderr)
        return 1

    from cyberwatch.storage import detect_alerts, import_jsonl, iter_alerts, iter_events

    try:
        if args.command == "import":
            result = import_jsonl(args.source, args.db)
            print(f"Inseridas: {result.inserted} | Repetidas: {result.repeated} | Inválidas: {result.invalid}")
            for error in result.errors:
                print(f"Linha {error.line}: {error.code}", file=sys.stderr)
        elif args.command == "detect":
            new, updated = detect_alerts(args.db)
            print(f"Alertas novos: {new} | Evidências atualizadas: {updated}")
        elif args.command == "alerts":
            for record in iter_alerts(args.db):
                print(json.dumps(record, ensure_ascii=True, sort_keys=True))
        else:
            for row in iter_events(args.db):
                print("\t".join(row))
    except InputError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1
    except (OSError, RuntimeError):
        print("Erro: io_error", file=sys.stderr)
        return 1
    except (sqlite3.Error, ValueError):
        print("Erro: database_error", file=sys.stderr)
        return 1
    return 0
