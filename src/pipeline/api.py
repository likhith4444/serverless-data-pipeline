"""Lambda #2: HTTP API behind API Gateway (payload format 2.0).

Routes:
  POST /uploads              -> pre-signed S3 PUT URL for a new CSV
  GET  /orders/{orderId}     -> a single processed order
  GET  /stats/{date}         -> daily aggregates (order count, units, revenue)
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import date

import boto3

from .config import get_settings
from .repository import OrderRepository, to_json_safe

_s3 = None
_repo = None

FILENAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}\.csv$")


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(to_json_safe(body)),
    }


def _clients():
    global _s3, _repo
    settings = get_settings()
    if _s3 is None:
        _s3 = boto3.client("s3")
    if _repo is None:
        _repo = OrderRepository(settings.orders_table, settings.stats_table)
    return settings, _s3, _repo


def create_upload(event, settings, s3) -> dict:
    try:
        payload = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return _response(400, {"error": "body must be JSON"})

    filename = payload.get("filename", "orders.csv")
    if not FILENAME_RE.match(filename):
        return _response(400, {"error": "filename must be a simple name ending in .csv"})

    key = f"{settings.raw_prefix}{date.today().isoformat()}/{uuid.uuid4().hex[:8]}-{filename}"
    url = s3.generate_presigned_url(
        "put_object",
        Params={"Bucket": settings.bucket_name, "Key": key, "ContentType": "text/csv"},
        ExpiresIn=settings.upload_url_ttl_seconds,
    )
    return _response(201, {"upload_url": url, "key": key, "expires_in": settings.upload_url_ttl_seconds})


def get_order(order_id: str, repo: OrderRepository) -> dict:
    item = repo.get_order(order_id)
    if not item:
        return _response(404, {"error": f"order '{order_id}' not found"})
    return _response(200, item)


def get_stats(day: str, repo: OrderRepository) -> dict:
    try:
        date.fromisoformat(day)
    except ValueError:
        return _response(400, {"error": "date must be YYYY-MM-DD"})
    item = repo.get_daily_stats(day) or {"order_date": day, "order_count": 0, "units_sold": 0, "revenue": 0}
    return _response(200, item)


def handler(event, context):
    settings, s3, repo = _clients()
    route = event.get("routeKey", "")
    params = event.get("pathParameters") or {}

    if route == "POST /uploads":
        return create_upload(event, settings, s3)
    if route == "GET /orders/{orderId}":
        return get_order(params.get("orderId", ""), repo)
    if route == "GET /stats/{date}":
        return get_stats(params.get("date", ""), repo)
    return _response(404, {"error": f"no route for '{route}'"})
