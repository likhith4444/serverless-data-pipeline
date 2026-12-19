import boto3
import pytest
from moto import mock_aws

BUCKET = "test-data-bucket"
ORDERS = "test-orders"
STATS = "test-daily-stats"


@pytest.fixture(autouse=True)
def aws_env(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("DATA_BUCKET", BUCKET)
    monkeypatch.setenv("ORDERS_TABLE", ORDERS)
    monkeypatch.setenv("STATS_TABLE", STATS)


@pytest.fixture
def aws(aws_env):
    """Fake S3 bucket + DynamoDB tables, matching the Terraform definitions."""
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket=BUCKET)
        ddb = boto3.resource("dynamodb", region_name="us-east-1")
        ddb.create_table(
            TableName=ORDERS,
            KeySchema=[{"AttributeName": "order_id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "order_id", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        ddb.create_table(
            TableName=STATS,
            KeySchema=[{"AttributeName": "order_date", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "order_date", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        # reset cached clients inside the handlers so they bind to the mock
        from pipeline import api, processor

        processor._s3 = processor._repo = None
        api._s3 = api._repo = None
        yield {"s3": s3, "ddb": ddb}
