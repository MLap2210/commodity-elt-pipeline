"""PostgreSQL query helpers for FastAPI endpoints (Member 3 ownership)."""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row


def get_database_url() -> str:
    """Read DATABASE_URL from environment."""
    return os.environ.get("DATABASE_URL", "").strip()


@contextmanager
def get_db_connection() -> Iterator[Any]:
    """Yield a psycopg connection configured with dict_row."""
    db_url = get_database_url()
    if not db_url:
        raise RuntimeError("DATABASE_URL is not configured")
    with psycopg.connect(db_url, row_factory=dict_row) as conn:
        yield conn


def fetch_aggregated_prices(
    symbol: str,
    granularity: str,
    year_month: str | None = None,
    feed_type: str = "spot",
) -> list[dict[str, Any]]:
    """Query `mart.commodity_prices_agg` filtered by symbol, feed_type, granularity, and optional YYYY-MM.

    TODO [Member 3]:
    1. Open connection via `get_db_connection()`.
    2. SELECT `bucket_start_utc, open, high, low, close, volume, pct_change, ma_7, volatility`
       FROM `mart.commodity_prices_agg` WHERE `symbol = %s AND feed_type = %s AND granularity = %s`.
    3. If `year_month` is provided (e.g. `'2026-01'`), filter with
       `TO_CHAR(bucket_start_utc AT TIME ZONE 'UTC', 'YYYY-MM') = %s`.
    4. ORDER BY `bucket_start_utc ASC` and return rows.
    """
    raise NotImplementedError("TODO [Member 3]: Implement fetch_aggregated_prices()")


def fetch_monthly_summary(symbol: str, feed_type: str = "spot") -> list[dict[str, Any]]:
    """Query `mart.monthly_summary` for a canonical symbol + feed_type sorted by `year_month ASC`.

    TODO [Member 3]: Implement SQL query returning rows matching `MonthlySummaryItem`
    (include `feed_type AS feed` or map `feed_type` to `feed`).
    """
    raise NotImplementedError("TODO [Member 3]: Implement fetch_monthly_summary()")
