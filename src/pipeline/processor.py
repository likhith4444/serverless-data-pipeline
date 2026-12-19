"""Lambda #1: triggered by S3 when a CSV lands under raw/.

Streams the file, validates each row, writes valid orders to DynamoDB
(idempotently), updates daily aggregates, and writes rejected rows with the
reason to quarantine/ so nothing is silently dropped.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import urllib.parse

import boto3

from .config import get_settings
from .repository import OrderRepository
from .validation import ValidationError, check_header, parse_row

logger = logging.getLogger()
logger.setLevel(logging.INFO)

_s3 = None
_repo = None


def _clients():
    """Create clients once per container (re-used across warm invocations)."""
    global _s3, _repo
    settings = get_settings()
    if _s3 is None:
        _s3 = boto3.client("s3")
    if _repo is None:
        _repo = OrderRepository(settings.orders_table, settings.stats_table)
    return settings, _s3, _repo


def process_object(bucket: str, key: str, s3, repo: OrderRepository, quarantine_prefix: str) -> dict:
    body = s3.get_object(Bucket=bucket, Key=key)["Body"]
    reader = csv.DictReader(io.TextIOWrapper(body, encoding="utf-8-sig"))
    check_header(reader.fieldnames)

    summary = {"file": key, "inserted": 0, "duplicates": 0, "rejected": 0}
    rejected_rows: list[dict] = []

    for line_no, row in enumerate(reader, start=2):  # line 1 is the header
        try:
            order = parse_row(row)
        except ValidationError as err:
            summary["rejected"] += 1
            rejected_rows.append({**row, "_line": line_no, "_error": str(err)})
            continue

        if repo.save_order(order, key):
            repo.add_to_daily_stats(order)
            summary["inserted"] += 1
        else:
            summary["duplicates"] += 1

    if rejected_rows:
        filename = key.rsplit("/", 1)[-1]
        quarantine_key = f"{quarantine_prefix}{filename}.errors.csv"
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=list(rejected_rows[0].keys()), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rejected_rows)
        s3.put_object(Bucket=bucket, Key=quarantine_key, Body=out.getvalue().encode("utf-8"))
        summary["quarantine_file"] = quarantine_key

    return summary


def handler(event, context):
    settings, s3, repo = _clients()
    results = []
    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])
        summary = process_object(bucket, key, s3, repo, settings.quarantine_prefix)
        logger.info(json.dumps({"event": "file_processed", **summary}))
        results.append(summary)
    return {"processed": results}
