
"""Pre-fetch quota guard and idempotent raw PostgreSQL loader."""

from __future__ import annotations

from typing import Any

from ingestion.config import RawPriceRecord


QUOTA_SQL = """
INSERT INTO ops.api_quota_log AS q (
    provider,
    usage_date,
    call_count
)
SELECT
    %(provider)s,
    CURRENT_DATE,
    %(planned_calls)s
WHERE %(planned_calls)s BETWEEN 1 AND %(daily_cap)s

ON CONFLICT (provider, usage_date)
DO UPDATE SET
    call_count = q.call_count + EXCLUDED.call_count

WHERE q.call_count + EXCLUDED.call_count <= %(daily_cap)s

RETURNING call_count;
"""


def check_and_increment_quota(
    conn: Any,
    provider: str,
    daily_cap: int,
    planned_calls: int = 1,
) -> bool:
    """Reserve API quota before making an HTTP request."""

    if not provider or not provider.strip():
        raise ValueError("Provider cannot be empty")

    if daily_cap < 0:
        raise ValueError("daily_cap cannot be negative")

    if planned_calls < 1:
        raise ValueError("planned_calls must be positive")

    if planned_calls > daily_cap:
        return False

    params = {
        "provider": provider,
        "daily_cap": daily_cap,
        "planned_calls": planned_calls,
    }

    # Use a dedicated, idle autocommit connection.
    with conn.transaction():

        cursor = conn.execute(QUOTA_SQL, params)

        result = cursor.fetchone()

    return result is not None




def upsert_raw_prices(
    conn: Any,
    records: list[RawPriceRecord],
) -> int:
    """Insert raw records and ignore existing duplicates."""

    import json

    if not records:
        return 0

    sql = """
    INSERT INTO raw.commodity_prices_raw (
        symbol,
        feed_type,
        source,
        interval,
        ts_utc,
        open,
        high,
        low,
        close,
        volume,
        raw_payload
    )
    VALUES (
        %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s,
        %s::jsonb
    )
    ON CONFLICT (
        symbol,
        feed_type,
        source,
        interval,
        ts_utc
    )
    DO NOTHING;
    """

    rows = [
        (
            record["symbol"],
            record["feed_type"],
            record["source"],
            record["interval"],
            record["ts_utc"],
            record["open"],
            record["high"],
            record["low"],
            record["close"],
            record["volume"],
            json.dumps(
                record["raw_payload"],
                ensure_ascii=False,
                allow_nan=False,
            ),
        )
        for record in records
    ]

    with conn.transaction():

        with conn.cursor() as cursor:

            cursor.executemany(sql, rows)

            inserted_count = max(cursor.rowcount, 0)

    return inserted_count
