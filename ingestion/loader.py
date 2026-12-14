"""Pre-fetch quota guard and idempotent raw PostgreSQL loader (Member 1 ownership)."""

from __future__ import annotations

from typing import Any

from ingestion.config import RawPriceRecord


def check_and_increment_quota(
    conn: Any,
    provider: str,
    daily_cap: int,
    planned_calls: int = 1,
) -> bool:
    """Atomically check and increment today's call count in `ops.api_quota_log` BEFORE HTTP fetch.

    TODO [Member 1]:
    1. Query/upsert `ops.api_quota_log` for `(provider, CURRENT_DATE)` inside a transaction.
    2. If `call_count + planned_calls > daily_cap`, roll back / return `False` without incrementing.
    3. Otherwise increment `call_count` and commit; return `True`.
    """
    raise NotImplementedError("TODO [Member 1]: Implement check_and_increment_quota()")


def upsert_raw_prices(conn: Any, records: list[RawPriceRecord]) -> int:
    """Insert or ignore normalized raw bars into `raw.commodity_prices_raw`.

    TODO [Member 1]:
    1. Use `INSERT INTO raw.commodity_prices_raw (symbol, feed_type, source, interval, ts_utc, open, high, low, close, volume, raw_payload) VALUES (...)
       ON CONFLICT (symbol, feed_type, source, interval, ts_utc) DO NOTHING`.
    2. Serialize `raw_payload` as JSON string (`json.dumps(...)`).
    3. Return total rows inserted / processed and log summary in `ops.pipeline_runs`.
    """
    raise NotImplementedError("TODO [Member 1]: Implement upsert_raw_prices()")
