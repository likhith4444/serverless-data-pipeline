"""Row-level validation and normalisation for incoming order CSV files."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

REQUIRED_COLUMNS = ("order_id", "customer_id", "order_date", "product", "quantity", "unit_price")
VALID_STATUSES = {"PLACED", "SHIPPED", "DELIVERED", "CANCELLED"}


class ValidationError(ValueError):
    """Raised when a single row cannot be accepted."""


@dataclass(frozen=True)
class Order:
    order_id: str
    customer_id: str
    order_date: str  # ISO date, YYYY-MM-DD
    product: str
    quantity: int
    unit_price: Decimal
    status: str

    @property
    def total(self) -> Decimal:
        return (self.unit_price * self.quantity).quantize(Decimal("0.01"))

    def to_item(self, source_key: str) -> dict:
        """Convert to a DynamoDB item (numbers must be Decimal, not float)."""
        return {
            "order_id": self.order_id,
            "customer_id": self.customer_id,
            "order_date": self.order_date,
            "product": self.product,
            "quantity": self.quantity,
            "unit_price": self.unit_price,
            "total": self.total,
            "status": self.status,
            "source_file": source_key,
        }


def check_header(columns: list[str] | None) -> None:
    missing = [c for c in REQUIRED_COLUMNS if c not in (columns or [])]
    if missing:
        raise ValidationError(f"missing required columns: {', '.join(missing)}")


def parse_row(row: dict[str, str]) -> Order:
    """Validate one CSV row and return a normalised Order, or raise ValidationError."""
    clean = {k.strip(): (v or "").strip() for k, v in row.items() if k}

    for col in REQUIRED_COLUMNS:
        if not clean.get(col):
            raise ValidationError(f"'{col}' is empty")

    try:
        order_date = datetime.strptime(clean["order_date"], "%Y-%m-%d").date().isoformat()
    except ValueError as exc:
        raise ValidationError(f"bad order_date '{clean['order_date']}' (expected YYYY-MM-DD)") from exc

    try:
        quantity = int(clean["quantity"])
    except ValueError as exc:
        raise ValidationError(f"quantity '{clean['quantity']}' is not an integer") from exc
    if quantity <= 0:
        raise ValidationError("quantity must be positive")

    try:
        unit_price = Decimal(clean["unit_price"]).quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise ValidationError(f"unit_price '{clean['unit_price']}' is not a number") from exc
    if unit_price < 0:
        raise ValidationError("unit_price cannot be negative")

    status = (clean.get("status") or "PLACED").upper()
    if status not in VALID_STATUSES:
        raise ValidationError(f"unknown status '{status}'")

    return Order(
        order_id=clean["order_id"],
        customer_id=clean["customer_id"],
        order_date=order_date,
        product=clean["product"],
        quantity=quantity,
        unit_price=unit_price,
        status=status,
    )
