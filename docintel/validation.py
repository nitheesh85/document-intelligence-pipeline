"""Business-rule validation. Catches wrong numbers that look plausible, which is the main risk of extraction."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from pydantic import ValidationError

from .extractors import Extraction
from .schema import REQUIRED_FIELDS, Invoice

TOLERANCE = Decimal("0.01")


@dataclass
class Validation:
    invoice: Invoice | None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _close(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= TOLERANCE


def validate(extraction: Extraction, today: date | None = None) -> Validation:
    today = today or date.today()
    data = {k: v for k, v in extraction.fields.items() if v is not None}
    errors = [f"missing required field: {f}" for f in REQUIRED_FIELDS if f not in data]
    if errors:
        return Validation(None, errors)
    try:
        invoice = Invoice(**data)
    except ValidationError as exc:
        return Validation(None, [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()])

    result = Validation(invoice)
    for i, item in enumerate(invoice.line_items, 1):
        if not _close(item.quantity * item.unit_price, item.amount):
            result.errors.append(
                f"line {i}: {item.quantity} x {item.unit_price} is {item.quantity * item.unit_price}, "
                f"but the amount is {item.amount}")

    items_sum = sum((i.amount for i in invoice.line_items), Decimal("0"))
    if invoice.line_items and invoice.subtotal is not None and not _close(items_sum, invoice.subtotal):
        result.errors.append(f"line items add up to {items_sum}, but the subtotal is {invoice.subtotal}")

    if invoice.subtotal is not None:
        if invoice.tax is not None:
            if not _close(invoice.subtotal + invoice.tax, invoice.total):
                result.errors.append(
                    f"subtotal {invoice.subtotal} + tax {invoice.tax} is {invoice.subtotal + invoice.tax}, "
                    f"but the total is {invoice.total}")
        elif not _close(invoice.subtotal, invoice.total):
            result.errors.append(f"total {invoice.total} differs from subtotal {invoice.subtotal} and no tax was found")
    elif invoice.line_items and not _close(items_sum + (invoice.tax or Decimal("0")), invoice.total):
        result.errors.append(f"line items plus tax come to {items_sum + (invoice.tax or Decimal('0'))}, "
                             f"but the total is {invoice.total}")

    if invoice.invoice_date > today + timedelta(days=30):
        result.errors.append(f"invoice date {invoice.invoice_date} is in the future")
    elif invoice.invoice_date < today - timedelta(days=3650):
        result.warnings.append(f"invoice date {invoice.invoice_date} is over 10 years old")
    return result
