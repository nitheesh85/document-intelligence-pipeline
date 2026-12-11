"""Measure extraction accuracy and routing quality on the labelled sample invoices.

Run:  python -m docintel.evaluate
The numbers that matter most are wrong_auto_approvals (must be 0) and field_precision.
"""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from .extractors import RuleExtractor
from .pipeline import Pipeline
from .routing import AUTO
from .schema import SCALAR_FIELDS, to_jsonable
from .store import SQLiteStore

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"


def same(field: str, got, expected) -> bool:
    if got is None or expected is None:
        return got is None and expected is None
    if field in {"subtotal", "tax", "total"}:
        return Decimal(str(got)) == Decimal(str(expected))
    return str(to_jsonable(got)).strip().lower() == str(expected).strip().lower()


def evaluate(samples: Path = SAMPLES) -> dict:
    truth = json.loads((samples / "ground_truth.json").read_text(encoding="utf-8"))
    extractor = RuleExtractor()
    pipeline = Pipeline(extractor, SQLiteStore(":memory:"))

    expected_present = extracted = correct = 0
    routed_right = wrong_auto = auto_count = 0
    rows = []
    for name, info in truth.items():
        text = (samples / "invoices" / name).read_text(encoding="utf-8")
        fields = extractor.extract(text).fields
        doc_ok = True
        for f in SCALAR_FIELDS:
            got, want = fields.get(f), info["fields"].get(f)
            expected_present += want is not None
            extracted += got is not None
            hit = same(f, got, want)
            correct += hit and want is not None
            doc_ok &= hit
        result = pipeline.process_text(name, text)
        routed_right += result.status == info["expected_status"]
        auto_count += result.status == AUTO
        wrong_auto += result.status == AUTO and not doc_ok
        rows.append((name, info["expected_status"], result.status, doc_ok))

    return {
        "documents": len(truth),
        "field_recall": correct / expected_present,
        "field_precision": correct / extracted,
        "routing_accuracy": routed_right / len(truth),
        "auto_approved": auto_count,
        "needs_review": len(truth) - auto_count,
        "wrong_auto_approvals": wrong_auto,
        "rows": rows,
    }


def to_markdown(m: dict) -> str:
    lines = [
        "| metric | value |", "|---|---|",
        f"| documents | {m['documents']} |",
        f"| field recall | {m['field_recall']:.2f} |",
        f"| field precision | {m['field_precision']:.2f} |",
        f"| routing accuracy | {m['routing_accuracy']:.2f} |",
        f"| auto-approved / sent to review | {m['auto_approved']} / {m['needs_review']} |",
        f"| wrong auto-approvals | {m['wrong_auto_approvals']} |",
        "", "| document | expected | actual | all fields correct |", "|---|---|---|---|",
    ]
    lines += [f"| {n} | {e} | {a} | {'yes' if ok else 'no'} |" for n, e, a, ok in m["rows"]]
    return "\n".join(lines)


def main() -> None:
    table = to_markdown(evaluate())
    print(table)
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    (out / "eval_results.md").write_text(table + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
