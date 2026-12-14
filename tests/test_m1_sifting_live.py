
import os
import math
import time
from datetime import datetime, timezone

import psycopg
import pytest
from dotenv import dotenv_values

from ingestion.config import ASSETS
from ingestion.connectors.sifting import (
    fetch_sifting_series,
)
from ingestion.loader import check_and_increment_quota


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_M1_LIVE_TESTS") != "1",
    reason="Live API test requires explicit permission",
)

env = dotenv_values(".env", encoding="utf-8-sig")

START = "2026-12-01"
END = "2026-12-05"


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
        WHERE provider = 'sifting'
          AND usage_date = CURRENT_DATE
        """
    ).fetchone()

    return row[0] if row else 0


@pytest.mark.parametrize(
    "symbol",
    ["GOLD", "OIL", "NATGAS"],
)
def test_sifting_live(symbol):

    api_key = (
        env.get("SIFTING_API_KEY") or ""
    ).strip()

    daily_cap = min(
        300,
        int(env.get("SIFTING_DAILY_CAP") or "300"),
    )

    assert api_key, "Missing SIFTING_API_KEY"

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
                provider="sifting",
                daily_cap=daily_cap,
            )

            if allowed:
                requests += 1

            return allowed

        # Avoid sending consecutive requests too quickly
        time.sleep(1.1)

        records = fetch_sifting_series(
            symbol=symbol,
            api_key=api_key,
            start=START,
            end=END,
            interval="1h",
            limit=1000,
            before_request=reserve_quota,
        )

        quota_after = get_quota_count(conn)

    assert records, f"No Spot data for {symbol}"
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

    # Validate normalized records
    for record in records:

        assert record["symbol"] == symbol
        assert record["feed_type"] == "spot"
        assert record["source"] == "sifting"
        assert record["interval"] == "1h"

        ts = record["ts_utc"]

        assert ts.tzinfo == timezone.utc
        assert start_dt <= ts < end_dt
        assert ts not in timestamps

        assert ts.minute == 0
        assert ts.second == 0
        assert ts.microsecond == 0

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

        assert isinstance(
            record["raw_payload"], dict
        )

    # Print summary
    print("\n" + "=" * 50)
    print("Provider: Sifting.io")
    print("Symbol:", symbol)
    print("Ticker:", ASSETS[symbol]["sifting"])
    print("Feed type: Spot")
    print("Unit:", ASSETS[symbol]["unit"])
    print("Interval: 1h")
    print("Records:", len(records))
    print("Volume available:", volume_count)
    print("API requests:", requests)
    print("Quota before:", quota_before)
    print("Quota after:", quota_after)
    print("First timestamp:", min(timestamps))
    print("Last timestamp:", max(timestamps))
    print("Minimum price:", min(
        r["low"] for r in records
    ))
    print("Maximum price:", max(
        r["high"] for r in records
    ))
    print("Duplicate records: 0")
    print("Data validation: PASSED")
