
import os
import math
import time

from unittest.mock import patch
from datetime import datetime, timezone

import httpx
import psycopg
import pytest

from dotenv import dotenv_values

from ingestion.config import ASSETS
from ingestion.fetcher import fetch_spot_series
from ingestion.loader import upsert_raw_prices


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_M1_E2E_TESTS") != "1",
    reason="Live Spot ingestion test",
)


env = dotenv_values(".env", encoding="utf-8-sig")

START = "2026-12-01"
END = "2026-12-05"

SYMBOLS = ["GOLD", "OIL", "NATGAS"]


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


def fetch_records(conn, symbol):

    sifting_key = (
        env.get("SIFTING_API_KEY") or ""
    ).strip()

    tiingo_key = (
        env.get("TIINGO_API_KEY") or ""
    ).strip()

    assert sifting_key, "Missing Sifting API key"
    assert tiingo_key, "Missing Tiingo API key"

    sifting_cap = min(
        300,
        int(env.get("SIFTING_DAILY_CAP") or "300"),
    )

    tiingo_cap = int(
        env.get("TIINGO_DAILY_CAP") or "450"
    )

    return fetch_spot_series(
        conn=conn,
        symbol=symbol,
        sifting_api_key=sifting_key,
        tiingo_api_key=tiingo_key,
        start=START,
        end=END,
        sifting_daily_cap=sifting_cap,
        tiingo_daily_cap=tiingo_cap,
    )


def validate_records(records, symbol):

    assert records, f"No Spot data for {symbol}"

    start_dt = datetime.fromisoformat(
        START
    ).replace(tzinfo=timezone.utc)

    end_dt = datetime.fromisoformat(
        END
    ).replace(tzinfo=timezone.utc)

    timestamps = set()

    for record in records:

        assert record["symbol"] == symbol
        assert record["feed_type"] == "spot"
        assert record["interval"] == "1h"

        assert record["source"] in (
            "sifting",
            "tiingo",
        )

        # Tiingo Spot only supports GOLD
        if record["source"] == "tiingo":
            assert symbol == "GOLD"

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

        assert isinstance(
            record["raw_payload"], dict
        )


def count_spot_records(conn):

    return conn.execute(
        """
        SELECT COUNT(*)
        FROM raw.commodity_prices_raw
        WHERE feed_type = 'spot'
        """
    ).fetchone()[0]


# TEST 1: Real Tiingo GOLD fallback
def test_gold_spot_fallback_live():

    with connect_db() as conn:

        # Simulate Sifting timeout.
        # Tiingo still uses the real API.
        with patch(
            "ingestion.fetcher.fetch_sifting_series",
            side_effect=httpx.ReadTimeout(
                "Simulated Sifting timeout"
            ),
        ):

            records = fetch_records(
                conn,
                "GOLD",
            )

        validate_records(records, "GOLD")

        assert all(
            record["source"] == "tiingo"
            for record in records
        )

    print("\n===== GOLD SPOT FALLBACK =====")
    print("Primary provider: Simulated timeout")
    print("Fallback provider: Tiingo")
    print("Ticker: XAUUSD")
    print("Feed: spot")
    print("Unit: USD/oz")
    print("Records:", len(records))
    print("Fallback: PASSED")


# TEST 2: Complete Spot ingestion
def test_spot_ingestion_e2e():

    all_records = []

    with connect_db() as conn:

        spot_before = count_spot_records(conn)

        print("\n===== SPOT INGESTION E2E =====")
        print("Spot records before:", spot_before)

        # STEP 1: Fetch real data
        for symbol in SYMBOLS:

            time.sleep(1.1)

            records = fetch_records(
                conn,
                symbol,
            )

            validate_records(
                records,
                symbol,
            )

            all_records.extend(records)

            print("\nSymbol:", symbol)
            print("Ticker:", ASSETS[symbol]["sifting"])
            print("Unit:", ASSETS[symbol]["unit"])
            print("Source:", records[0]["source"])
            print("Fetched:", len(records))

        # STEP 2: Insert into RAW
        inserted = upsert_raw_prices(
            conn,
            all_records,
        )

        # STEP 3: Verify idempotency
        duplicate_inserted = upsert_raw_prices(
            conn,
            all_records,
        )

        assert duplicate_inserted == 0

        spot_after = count_spot_records(conn)

        print("\n===== INSERT SUMMARY =====")
        print("Fetched:", len(all_records))
        print("Inserted:", inserted)
        print("Duplicate insert:", duplicate_inserted)
        print("Spot before:", spot_before)
        print("Spot after:", spot_after)

    # STEP 4: Verify committed records
    with connect_db() as conn:

        for record in all_records:

            row = conn.execute(
                """
                SELECT COUNT(*)
                FROM raw.commodity_prices_raw
                WHERE symbol = %s
                  AND feed_type = %s
                  AND source = %s
                  AND interval = %s
                  AND ts_utc = %s
                """,
                (
                    record["symbol"],
                    record["feed_type"],
                    record["source"],
                    record["interval"],
                    record["ts_utc"],
                ),
            ).fetchone()

            assert row[0] == 1

    print("\nDatabase persistence: PASSED")
    print("Idempotency: PASSED")
    print("SPOT INGESTION: SUCCESS")
