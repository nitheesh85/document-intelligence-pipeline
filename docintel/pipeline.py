"""The pipeline: extract -> validate -> route -> store, plus the human review actions."""
from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field
from datetime import date

from .extractors import ClaudeExtractor, Extraction, Extractor, RuleExtractor
from .routing import AUTO, REVIEW, route
from .schema import to_jsonable
from .store import SQLiteStore, SQLStore, now
from .validation import validate

APPROVED = "approved"
REJECTED = "rejected"


class ReviewError(ValueError):
    """Raised when a review action is not allowed or a correction does not validate."""

    def __init__(self, message: str, errors: list[str] | None = None):
        super().__init__(message)
        self.errors = errors or []


@dataclass
class ProcessResult:
    doc_id: str
    status: str
    reasons: list[str] = field(default_factory=list)
    invoice: dict | None = None


class Pipeline:
    def __init__(self, extractor: Extractor, store: SQLStore, min_confidence: float = 0.85,
                 today: date | None = None):
        self.extractor, self.store = extractor, store
        self.min_confidence, self.today = min_confidence, today

    def process_text(self, filename: str, text: str) -> ProcessResult:
        extraction = self.extractor.extract(text)
        validation = validate(extraction, self.today)
        decision = route(extraction, validation, self.min_confidence)
        status, reasons = decision.status, list(decision.reasons)

        dedupe_key = None
        if validation.invoice:
            inv = validation.invoice
            dedupe_key = f"{inv.vendor.strip().lower()}|{inv.invoice_number.strip().lower()}"
            if (original := self.store.find_duplicate(dedupe_key)):
                status = REVIEW
                reasons.append(f"possible duplicate of document {original}")

        doc_id = uuid.uuid4().hex[:12]
        invoice = to_jsonable(validation.invoice.model_dump()) if validation.invoice else None
        self.store.add({
            "id": doc_id, "filename": filename, "status": status, "text": text,
            "extracted": {"fields": to_jsonable(extraction.fields), "confidence": extraction.confidence,
                          "notes": extraction.notes},
            "invoice": invoice, "reasons": reasons, "dedupe_key": dedupe_key, "created_at": now(),
        })
        return ProcessResult(doc_id, status, reasons, invoice)

    def process_file(self, path) -> ProcessResult:
        from pathlib import Path

        p = Path(path)
        return self.process_text(p.name, p.read_text(encoding="utf-8"))

    # ----- human review -----
    def _pending(self, doc_id: str) -> dict:
        doc = self.store.get(doc_id)
        if doc is None:
            raise KeyError(doc_id)
        if doc["status"] != REVIEW:
            raise ReviewError(f"document {doc_id} is {doc['status']}, not awaiting review")
        return doc

    def approve(self, doc_id: str, reviewer: str) -> None:
        """Approve the extraction as it is. Only possible when it forms a valid invoice."""
        doc = self._pending(doc_id)
        if doc["invoice"] is None:
            raise ReviewError("this document has no valid invoice yet; correct the fields instead")
        self.store.update_review(doc_id, APPROVED, reviewer)

    def reject(self, doc_id: str, reviewer: str, reason: str = "") -> None:
        doc = self._pending(doc_id)
        reasons = doc["reasons"] + ([f"rejected: {reason}"] if reason else [])
        self.store.update_review(doc_id, REJECTED, reviewer, reasons=reasons)

    def correct(self, doc_id: str, corrections: dict[str, str], reviewer: str) -> dict:
        """Apply a reviewer's corrections, validate again, and approve only if the result is consistent."""
        doc = self._pending(doc_id)
        fields = dict(doc["extracted"]["fields"])
        fields.update({k: v for k, v in corrections.items() if v not in (None, "")})
        validation = validate(Extraction(fields=fields), self.today)
        if not validation.ok:
            raise ReviewError("corrections do not produce a valid invoice", validation.errors)
        invoice = to_jsonable(validation.invoice.model_dump())
        self.store.update_review(doc_id, APPROVED, reviewer, invoice=invoice)
        return invoice


def build_pipeline_from_env() -> Pipeline:
    """DATABASE_URL=postgresql://... uses PostgreSQL, otherwise SQLite at DOCINTEL_DB.
    EXTRACTOR=claude uses the Anthropic API, otherwise the rule-based extractor."""
    url = os.getenv("DATABASE_URL", "")
    if url.startswith("postgres"):
        from .store import PostgresStore

        store = PostgresStore(url)
    else:
        store = SQLiteStore(os.getenv("DOCINTEL_DB", "docintel.db"))
    extractor = ClaudeExtractor() if os.getenv("EXTRACTOR", "rules") == "claude" else RuleExtractor()
    return Pipeline(extractor, store, float(os.getenv("MIN_CONFIDENCE", "0.85")))
