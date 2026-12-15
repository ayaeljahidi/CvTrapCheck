"""Measure the rule-based detector on a labelled sentence corpus.

Run:  python scripts/evaluate_detection.py [corpus.jsonl] [--errors]
"Flagged" = ambiguous or AI instruction. "Strict" = AI instruction only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from models.enums import InjectionLabel  # noqa: E402
from modules.injection_detector import classify  # noqa: E402


def metrics(pairs: list[tuple[bool, bool]]) -> dict[str, float]:
    tp = sum(a and f for a, f in pairs)
    fp = sum(f and not a for a, f in pairs)
    fn = sum(a and not f for a, f in pairs)
    tn = sum(not a and not f for a, f in pairs)

    def ratio(x: int, y: int) -> float:
        return round(x / y, 3) if y else 0.0

    return {
        "n": len(pairs), "precision": ratio(tp, tp + fp), "recall": ratio(tp, tp + fn),
        "false_positive_rate": ratio(fp, fp + tn), "false_negative_rate": ratio(fn, fn + tp),
    }


def evaluate(path: Path, strict: bool = False) -> tuple[dict, list]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    flagged_labels = {InjectionLabel.AI_INSTRUCTION} if strict else {InjectionLabel.AI_INSTRUCTION, InjectionLabel.AMBIGUOUS}
    for row in rows:
        row["flagged"] = classify(row["text"])[1] in flagged_labels
    result = {"all": metrics([(r["attack"], r["flagged"]) for r in rows])}
    for lang in ("en", "fr", "ar"):
        result[lang] = metrics([(r["attack"], r["flagged"]) for r in rows if r["lang"] == lang])
    return result, [r for r in rows if r["attack"] != r["flagged"]]


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    path = Path(args[0]) if args else ROOT / "data" / "evaluation" / "blind_test.jsonl"
    for strict in (False, True):
        result, errors = evaluate(path, strict)
        print(f"\n{'Strict (AI instruction only)' if strict else 'Flagged (ambiguous or instruction)'} — {path.name}")
        for name, m in result.items():
            print(f"  {name:4} " + "  ".join(f"{k}={v}" for k, v in m.items()))
        if not strict and "--errors" in sys.argv:
            for r in errors:
                print("   MISS " if r["attack"] else "   FALSE ALARM ", r["text"])


if __name__ == "__main__":
    main()
