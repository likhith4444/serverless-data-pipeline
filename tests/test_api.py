import json

from conftest import BUCKET

from pipeline import api, processor


def call(route, path_params=None, body=None):
    event = {"routeKey": route, "pathParameters": path_params}
    if body is not None:
        event["body"] = json.dumps(body)
    resp = api.handler(event, None)
    return resp["statusCode"], json.loads(resp["body"])


def seed(aws):
    csv = (
        "order_id,customer_id,order_date,product,quantity,unit_price\nORD-1,C-1,2026-11-30,Keyboard,2,25.00\n"
    )
    aws["s3"].put_object(Bucket=BUCKET, Key="raw/seed.csv", Body=csv.encode())
    event = {"Records": [{"s3": {"bucket": {"name": BUCKET}, "object": {"key": "raw/seed.csv"}}}]}
    processor.handler(event, None)


def test_create_upload_returns_presigned_url(aws):
    status, body = call("POST /uploads", body={"filename": "nov.csv"})
    assert status == 201
    assert body["key"].startswith("raw/") and body["key"].endswith("-nov.csv")
    assert "Signature=" in body["upload_url"]


def test_create_upload_rejects_unsafe_filename(aws):
    status, body = call("POST /uploads", body={"filename": "../../etc/passwd"})
    assert status == 400


def test_get_order(aws):
    seed(aws)
    status, body = call("GET /orders/{orderId}", {"orderId": "ORD-1"})
    assert status == 200
    assert body["total"] == 50
    assert body["product"] == "Keyboard"


def test_get_missing_order_is_404(aws):
    status, _ = call("GET /orders/{orderId}", {"orderId": "nope"})
    assert status == 404


def test_get_stats(aws):
    seed(aws)
    status, body = call("GET /stats/{date}", {"date": "2026-11-30"})
    assert status == 200
    assert body == {"order_date": "2026-11-30", "order_count": 1, "units_sold": 2, "revenue": 50}


def test_stats_for_empty_day_returns_zeros(aws):
    status, body = call("GET /stats/{date}", {"date": "2026-01-01"})
    assert status == 200 and body["order_count"] == 0


def test_stats_bad_date_is_400(aws):
    status, _ = call("GET /stats/{date}", {"date": "yesterday"})
    assert status == 400


def test_unknown_route_is_404(aws):
    status, _ = call("DELETE /orders/{orderId}", {"orderId": "ORD-1"})
    assert status == 404
