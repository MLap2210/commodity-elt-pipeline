
import os
import math
from datetime import datetime, timezone

import psycopg
import pytest
from dotenv import dotenv_values

from ingestion.config import ASSETS
from ingestion.connectors.alpaca import fetch_alpaca_series
from ingestion.loader import check_and_increment_quota


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_M1_LIVE_TESTS") != "1",
    reason="Live API test requires explicit permission",
)


env = dotenv_values(".env", encoding="utf-8-sig")

START = "2026-01-01T00:00:00Z"
END = "2026-01-10T00:00:00Z"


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
        WHERE provider = 'alpaca'
          AND usage_date = CURRENT_DATE
        """
    ).fetchone()

    return row[0] if row else 0


@pytest.mark.parametrize(
    "symbol",
    ["GOLD", "OIL", "NATGAS"],
)
def test_alpaca_live(symbol):

    api_key = (env.get("ALPACA_API_KEY") or "").strip()
    secret_key = (env.get("ALPACA_SECRET_KEY") or "").strip()

    daily_cap = int(
        env.get("ALPACA_DAILY_CAP") or "1000"
    )

    assert api_key, "Missing ALPACA_API_KEY"
    assert secret_key, "Missing ALPACA_SECRET_KEY"

    requests = 0

    with connect_db() as conn:

        quota_before = get_quota_count(conn)

        def reserve_quota():

            nonlocal requests

            allowed = check_and_increment_quota(
                conn,
                provider="alpaca",
                daily_cap=daily_cap,
            )

            if allowed:
                requests += 1

            return allowed

        # Fetch real ETF data
        records = fetch_alpaca_series(
            symbol=symbol,
            api_key=api_key,
            secret_key=secret_key,
            start=START,
            end=END,
            timeframe="1Hour",
            limit=1000,
            feed="iex",
            before_request=reserve_quota,
        )

        quota_after = get_quota_count(conn)

    # Validate results
    assert len(records) > 0, "No data returned"
    assert requests > 0
    assert quota_after >= quota_before + requests

    timestamps = set()

    start_dt = datetime.fromisoformat(
        START.replace("Z", "+00:00")
    )

    end_dt = datetime.fromisoformat(
        END.replace("Z", "+00:00")
    )

    for record in records:

        assert record["symbol"] == symbol
        assert record["feed_type"] == "etf"
        assert record["source"] == "alpaca"
        assert record["interval"] == "1h"

        ts = record["ts_utc"]

        assert ts.tzinfo == timezone.utc
        assert start_dt <= ts <= end_dt
        assert ts not in timestamps

        timestamps.add(ts)

        prices = [
            record["open"],
            record["high"],
            record["low"],
            record["close"],
        ]

        assert all(
            math.isfinite(price) and price > 0
            for price in prices
        )

        assert record["low"] <= min(
            record["open"],
            record["close"],
        )

        assert record["high"] >= max(
            record["open"],
            record["close"],
        )

        if record["volume"] is not None:
            assert math.isfinite(record["volume"])
            assert record["volume"] >= 0

    # Print safe summary
    print("\n" + "=" * 50)
    print("Symbol:", symbol)
    print("Ticker:", ASSETS[symbol]["alpaca"])
    print("Feed type: ETF")
    print("Unit: USD/share")
    print("Interval: 1h")
    print("Records:", len(records))
    print("API requests:", requests)
    print("Quota before:", quota_before)
    print("Quota after:", quota_after)
    print("First timestamp:", min(timestamps))
    print("Last timestamp:", max(timestamps))
    print("Duplicate records: 0")
    print("Data validation: PASSED")
