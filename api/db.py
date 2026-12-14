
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
    """Query aggregated prices by symbol, feed, granularity and optional month."""

    query = """
        SELECT
            bucket_start_utc,
            open,
            high,
            low,
            close,
            volume,
            pct_change,
            ma_7,
            volatility
        FROM mart.commodity_prices_agg
        WHERE symbol = %s
        AND feed_type = %s
        AND granularity = %s
    """

    params = [symbol, feed_type, granularity]

    if year_month is not None:
        query += """
            AND TO_CHAR(
                bucket_start_utc AT TIME ZONE 'UTC',
                'YYYY-MM'
            ) = %s
        """
        params.append(year_month)

    query += " ORDER BY bucket_start_utc ASC"

    with get_db_connection() as conn:
        rows = conn.execute(query, params).fetchall()

    return rows


def fetch_monthly_summary(
    symbol: str,
    feed_type: str = "spot",
) -> list[dict[str, Any]]:
    """Query monthly summary by symbol and feed type."""

    query = """
        SELECT
            symbol,
            feed_type AS feed,
            year_month,
            avg_close,
            min_low,
            max_high,
            monthly_return_pct,
            data_points
        FROM mart.monthly_summary
        WHERE symbol = %s
        AND feed_type = %s
        ORDER BY year_month ASC
    """

    params = [symbol, feed_type]

    with get_db_connection() as conn:
        rows = conn.execute(query, params).fetchall()

    return rows
