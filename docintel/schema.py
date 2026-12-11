from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

REQUIRED_FIELDS = ("invoice_number", "invoice_date", "vendor", "currency", "total")
SCALAR_FIELDS = ("invoice_number", "invoice_date", "vendor", "currency", "subtotal", "tax", "total")


class LineItem(BaseModel):
    description: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal


class Invoice(BaseModel):
    """The validated target shape. Money uses Decimal so arithmetic checks are exact."""

    invoice_number: str = Field(min_length=1)
    invoice_date: date
    vendor: str = Field(min_length=1)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    total: Decimal = Field(gt=0)
    line_items: list[LineItem] = Field(default_factory=list)


def to_jsonable(value: Any) -> Any:
    """Convert Decimal and date (and containers of them) to JSON-safe values."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    return value
