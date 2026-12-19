from decimal import Decimal

import pytest

from pipeline.validation import ValidationError, check_header, parse_row

GOOD = {
    "order_id": "ORD-1",
    "customer_id": "C-9",
    "order_date": "2026-11-30",
    "product": "Keyboard",
    "quantity": "3",
    "unit_price": "19.995",
    "status": "shipped",
}


def test_parses_and_normalises_a_valid_row():
    order = parse_row(GOOD)
    assert order.quantity == 3
    assert order.unit_price == Decimal("20.00")  # rounded to cents
    assert order.total == Decimal("60.00")
    assert order.status == "SHIPPED"


def test_status_defaults_to_placed():
    row = {k: v for k, v in GOOD.items() if k != "status"}
    assert parse_row(row).status == "PLACED"


@pytest.mark.parametrize(
    "field,value,message",
    [
        ("order_id", "", "empty"),
        ("order_date", "30/11/2026", "order_date"),
        ("quantity", "two", "integer"),
        ("quantity", "0", "positive"),
        ("unit_price", "abc", "number"),
        ("unit_price", "-1", "negative"),
        ("status", "LOST", "status"),
    ],
)
def test_rejects_bad_rows(field, value, message):
    with pytest.raises(ValidationError, match=message):
        parse_row({**GOOD, field: value})


def test_header_check_lists_missing_columns():
    with pytest.raises(ValidationError, match="quantity, unit_price"):
        check_header(["order_id", "customer_id", "order_date", "product"])
