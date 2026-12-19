"""DynamoDB access layer."""

from __future__ import annotations

from decimal import Decimal

import boto3
from botocore.exceptions import ClientError

from .validation import Order


class OrderRepository:
    def __init__(self, orders_table: str, stats_table: str, dynamodb=None):
        dynamodb = dynamodb or boto3.resource("dynamodb")
        self.orders = dynamodb.Table(orders_table)
        self.stats = dynamodb.Table(stats_table)

    def save_order(self, order: Order, source_key: str) -> bool:
        """Insert an order exactly once.

        Uses a conditional write so re-processing the same file (S3 retries,
        duplicate uploads) never creates duplicates. Returns False if the
        order already existed.
        """
        try:
            self.orders.put_item(
                Item=order.to_item(source_key),
                ConditionExpression="attribute_not_exists(order_id)",
            )
            return True
        except ClientError as err:
            if err.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    def add_to_daily_stats(self, order: Order) -> None:
        """Atomically increment the per-day aggregates (no read-modify-write race)."""
        self.stats.update_item(
            Key={"order_date": order.order_date},
            UpdateExpression="ADD order_count :one, units_sold :qty, revenue :rev",
            ExpressionAttributeValues={
                ":one": 1,
                ":qty": order.quantity,
                ":rev": order.total,
            },
        )

    def get_order(self, order_id: str) -> dict | None:
        return self.orders.get_item(Key={"order_id": order_id}).get("Item")

    def get_daily_stats(self, order_date: str) -> dict | None:
        return self.stats.get_item(Key={"order_date": order_date}).get("Item")


def to_json_safe(value):
    """DynamoDB returns Decimal; convert recursively for json.dumps."""
    if isinstance(value, list):
        return [to_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {k: to_json_safe(v) for k, v in value.items()}
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value
