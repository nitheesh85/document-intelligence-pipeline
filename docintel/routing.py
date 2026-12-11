"""Decide whether a document can be auto-approved or needs a person."""
from __future__ import annotations

from dataclasses import dataclass

from .extractors import Extraction
from .schema import REQUIRED_FIELDS
from .validation import Validation

AUTO = "auto_approved"
REVIEW = "needs_review"


@dataclass
class Decision:
    status: str
    reasons: list[str]


def route(extraction: Extraction, validation: Validation, min_confidence: float = 0.85) -> Decision:
    """Auto-approve only when validation passes and every required field was read with high confidence.
    Anything else goes to the review queue with the reasons spelled out."""
    reasons = list(validation.errors)
    for name in REQUIRED_FIELDS:
        if name in extraction.fields:
            conf = extraction.confidence.get(name, 0.0)
            if conf < min_confidence:
                reasons.append(f"low confidence for {name} ({conf:.2f})")
    return Decision(REVIEW if reasons else AUTO, reasons)
