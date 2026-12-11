"""Command line: process documents, then work the review queue.

  python -m docintel process samples/invoices/*.txt
  python -m docintel review list
  python -m docintel review correct <id> --reviewer asha --set invoice_number=INV-9
"""
from __future__ import annotations

import argparse
import json
import sys

from .extractors import ClaudeExtractor, RuleExtractor
from .pipeline import Pipeline, ReviewError
from .store import SQLiteStore


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="docintel")
    parser.add_argument("--db", default="docintel.db", help="SQLite file (default docintel.db)")
    parser.add_argument("--llm", action="store_true", help="extract with Claude (needs ANTHROPIC_API_KEY)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("process", help="extract and route documents")
    p.add_argument("files", nargs="+")

    review = sub.add_parser("review", help="work the review queue")
    rsub = review.add_subparsers(dest="action", required=True)
    rsub.add_parser("list", help="list documents awaiting review")
    show = rsub.add_parser("show")
    show.add_argument("id")
    for name in ("approve", "reject", "correct"):
        r = rsub.add_parser(name)
        r.add_argument("id")
        r.add_argument("--reviewer", required=True)
        if name == "reject":
            r.add_argument("--reason", default="")
        if name == "correct":
            r.add_argument("--set", action="append", default=[], metavar="FIELD=VALUE")
    args = parser.parse_args(argv)

    try:
        extractor = ClaudeExtractor() if args.llm else RuleExtractor()
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    pipeline = Pipeline(extractor, SQLiteStore(args.db))

    if args.command == "process":
        for path in args.files:
            result = pipeline.process_file(path)
            print(f"{result.doc_id}  {result.status:<13}  {path}")
            for reason in result.reasons:
                print(f"    - {reason}")
        return 0

    try:
        if args.action == "list":
            for doc in pipeline.store.list("needs_review"):
                print(f"{doc['id']}  {doc['filename']}: {'; '.join(doc['reasons'])}")
        elif args.action == "show":
            doc = pipeline.store.get(args.id)
            if doc is None:
                print("error: document not found", file=sys.stderr)
                return 1
            doc.pop("text")
            print(json.dumps(doc, indent=2))
        elif args.action == "approve":
            pipeline.approve(args.id, args.reviewer)
            print("approved")
        elif args.action == "reject":
            pipeline.reject(args.id, args.reviewer, args.reason)
            print("rejected")
        elif args.action == "correct":
            changes = dict(item.split("=", 1) for item in args.set if "=" in item)
            pipeline.correct(args.id, changes, args.reviewer)
            print("corrected and approved")
    except KeyError:
        print("error: document not found", file=sys.stderr)
        return 1
    except ReviewError as exc:
        print(f"error: {exc}", file=sys.stderr)
        for e in exc.errors:
            print(f"  - {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
