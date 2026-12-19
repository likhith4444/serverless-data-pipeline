from decimal import Decimal

import pytest
from conftest import BUCKET, ORDERS, STATS

from pipeline import processor
from pipeline.validation import ValidationError

CSV = (
    "order_id,customer_id,order_date,product,quantity,unit_price,status\n"
    "ORD-1,C-1,2026-11-30,Keyboard,2,25.00,PLACED\n"
    "ORD-2,C-2,2026-11-30,Mouse,1,10.50,SHIPPED\n"
    "ORD-3,C-3,not-a-date,Monitor,1,199.99,PLACED\n"
    "ORD-4,C-1,2026-12-01,Cable,4,5.00,DELIVERED\n"
)


def s3_event(key):
    return {"Records": [{"s3": {"bucket": {"name": BUCKET}, "object": {"key": key}}}]}


def upload(aws, key, body=CSV):
    aws["s3"].put_object(Bucket=BUCKET, Key=key, Body=body.encode())


def test_valid_rows_are_stored_and_aggregated(aws):
    upload(aws, "raw/batch1.csv")
    result = processor.handler(s3_event("raw/batch1.csv"), None)

    summary = result["processed"][0]
    assert summary["inserted"] == 3
    assert summary["rejected"] == 1

    orders = aws["ddb"].Table(ORDERS)
    assert orders.get_item(Key={"order_id": "ORD-1"})["Item"]["total"] == Decimal("50.00")

    stats = aws["ddb"].Table(STATS).get_item(Key={"order_date": "2026-11-30"})["Item"]
    assert stats["order_count"] == 2
    assert stats["units_sold"] == 3
    assert stats["revenue"] == Decimal("60.50")


def test_bad_rows_go_to_quarantine_with_reason(aws):
    upload(aws, "raw/batch1.csv")
    summary = processor.handler(s3_event("raw/batch1.csv"), None)["processed"][0]

    assert summary["quarantine_file"] == "quarantine/batch1.csv.errors.csv"
    body = aws["s3"].get_object(Bucket=BUCKET, Key=summary["quarantine_file"])["Body"].read().decode()
    assert "ORD-3" in body
    assert "bad order_date" in body


def test_reprocessing_is_idempotent(aws):
    upload(aws, "raw/batch1.csv")
    processor.handler(s3_event("raw/batch1.csv"), None)
    second = processor.handler(s3_event("raw/batch1.csv"), None)["processed"][0]

    assert second["inserted"] == 0
    assert second["duplicates"] == 3
    stats = aws["ddb"].Table(STATS).get_item(Key={"order_date": "2026-11-30"})["Item"]
    assert stats["order_count"] == 2  # not double counted


def test_url_encoded_keys_are_decoded(aws):
    upload(aws, "raw/my orders.csv")
    summary = processor.handler(s3_event("raw/my+orders.csv"), None)["processed"][0]
    assert summary["inserted"] == 3


def test_file_with_missing_columns_fails_loudly(aws):
    upload(aws, "raw/bad.csv", "order_id,product\nORD-9,Desk\n")
    with pytest.raises(ValidationError, match="missing required columns"):
        processor.handler(s3_event("raw/bad.csv"), None)
