"""Score the separately labeled, bundled synthetic evaluation set."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from cyberwatch.storage import detect_alerts, import_jsonl, iter_alerts, iter_events

ROOT = Path(__file__).parent


def evaluate(labeled: dict[str, bool], detected: set[str]) -> dict:
    counts = dict(TP=0, FP=0, TN=0, FN=0)
    cases = {}
    if not detected <= labeled.keys():
        raise ValueError("unlabeled_detection")
    for success_id, positive in labeled.items():
        found = success_id in detected
        label = ("T" if found == positive else "F") + ("P" if found else "N")
        counts[label] += 1
        cases[success_id] = label
    precision_denominator = counts["TP"] + counts["FP"]
    recall_denominator = counts["TP"] + counts["FN"]
    return {
        **counts,
        "precisao": counts["TP"] / precision_denominator if precision_denominator else None,
        "revocacao": counts["TP"] / recall_denominator if recall_denominator else None,
        "cenarios": cases,
    }


def run() -> dict:
    labels = json.loads((ROOT / "labels.json").read_text(encoding="utf-8"))
    with TemporaryDirectory() as tmp:
        db = Path(tmp) / "evaluation.sqlite"
        result = import_jsonl(ROOT / "auth-eval.jsonl", db)
        if result.invalid or result.repeated:
            raise ValueError("invalid_evaluation_input")
        if {row[0] for row in iter_events(db) if row[-1] == "success"} != labels.keys():
            raise ValueError("evaluation_labels_mismatch")
        detect_alerts(db)
        return evaluate(labels, {alert["success_id"] for alert in iter_alerts(db)})


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
