
import os
import math
from datetime import datetime, timezone

import psycopg
import pytest
from dotenv import dotenv_values

from ingestion.config import ASSETS
from ingestion.connectors.fallback_provider import (
    fetch_fallback_series,
)
from ingestion.loader import check_and_increment_quota


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_M1_LIVE_TESTS") != "1",
    reason="Live API test requires explicit permission",
)

env = dotenv_values(".env", encoding="utf-8-sig")

START = "2026-01-01"
END = "2026-01-10"


def connect_db():

    return psycopg.connect(
        host="127.0.0.1",
        port=5433,
        dbname=env.get("POSTGRES_DB") or "commodity_elt",
        user=env.get("POSTGRES_USER") or "commodity",
        password=env.get("POSTGRES_PASSWORD") or "",
        autocommit=True,
        connect_timeout=5,
        options="-c timezone=UTC -c statement_timeout=8000",
    )


def get_quota_count(conn):

    row = conn.execute(
        """
        SELECT call_count
        FROM ops.api_quota_log
        WHERE provider = 'tiingo'
          AND usage_date = CURRENT_DATE
        """
    ).fetchone()

    return row[0] if row else 0


@pytest.mark.parametrize(
    "symbol",
    ["GOLD", "OIL", "NATGAS"],
)
def test_tiingo_live(symbol):

    api_key = (
        env.get("TIINGO_API_KEY") or ""
    ).strip()

    daily_cap = int(
        env.get("TIINGO_DAILY_CAP") or "450"
    )

    assert api_key, "Missing TIINGO_API_KEY"

    requests = 0

    with connect_db() as conn:

        quota_before = get_quota_count(conn)

        def reserve_quota():

            nonlocal requests

            # Maximum one request per ticker
            if requests >= 1:
                return False

            allowed = check_and_increment_quota(
                conn,
                provider="tiingo",
                daily_cap=daily_cap,
            )

            if allowed:
                requests += 1

            return allowed

        records = fetch_fallback_series(
            symbol=symbol,
            feed_type="etf",
            tiingo_api_key=api_key,
            interval="1h",
            start=START,
            end=END,
            before_request=reserve_quota,
        )

        quota_after = get_quota_count(conn)

    # Validate records
    assert len(records) > 0, "No data returned"
    assert requests == 1
    assert quota_after >= quota_before + requests

    timestamps = set()
    volume_count = 0

    start_dt = datetime.fromisoformat(
        START
    ).replace(tzinfo=timezone.utc)

    end_dt = datetime.fromisoformat(
        END
    ).replace(tzinfo=timezone.utc)

    for record in records:

        assert record["symbol"] == symbol
        assert record["feed_type"] == "etf"
        assert record["source"] == "tiingo"
        assert record["interval"] == "1h"

        ts = record["ts_utc"]

        assert ts.tzinfo == timezone.utc
        assert start_dt <= ts < end_dt
        assert ts not in timestamps

        timestamps.add(ts)

        o = record["open"]
        h = record["high"]
        l = record["low"]
        c = record["close"]

        assert all(
            math.isfinite(x) and x > 0
            for x in (o, h, l, c)
        )

        assert l <= min(o, c) <= max(o, c) <= h

        volume = record["volume"]

        if volume is not None:

            assert math.isfinite(volume)
            assert volume >= 0

            volume_count += 1

        assert isinstance(record["raw_payload"], dict)

    # Print summary
    print("\n" + "=" * 50)
    print("Provider: Tiingo")
    print("Symbol:", symbol)
    print("Ticker:", ASSETS[symbol]["alpaca"])
    print("Feed type: ETF")
    print("Unit: USD/share")
    print("Interval: 1h")
    print("Records:", len(records))
    print("Volume available:", volume_count)
    print("API requests:", requests)
    print("Quota before:", quota_before)
    print("Quota after:", quota_after)
    print("First timestamp:", min(timestamps))
    print("Last timestamp:", max(timestamps))
    print("Duplicate records: 0")
    print("Data validation: PASSED")
