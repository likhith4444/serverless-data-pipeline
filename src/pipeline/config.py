"""Runtime configuration, read from Lambda environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    bucket_name: str
    orders_table: str
    stats_table: str
    raw_prefix: str = "raw/"
    quarantine_prefix: str = "quarantine/"
    upload_url_ttl_seconds: int = 900


def get_settings() -> Settings:
    return Settings(
        bucket_name=os.environ["DATA_BUCKET"],
        orders_table=os.environ["ORDERS_TABLE"],
        stats_table=os.environ["STATS_TABLE"],
        raw_prefix=os.environ.get("RAW_PREFIX", "raw/"),
        quarantine_prefix=os.environ.get("QUARANTINE_PREFIX", "quarantine/"),
        upload_url_ttl_seconds=int(os.environ.get("UPLOAD_URL_TTL_SECONDS", "900")),
    )
