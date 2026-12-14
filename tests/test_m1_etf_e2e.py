
import os

import psycopg
import pytest
from dotenv import dotenv_values

from ingestion.fetcher import fetch_etf_series
from ingestion.loader import upsert_raw_prices
from ingestion.config import ASSETS


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_M1_E2E_TESTS") != "1",
    reason="Live ingestion writes real data to local RAW",
)

env = dotenv_values(".env", encoding="utf-8-sig")

START = "2026-01-06"
END = "2026-01-10"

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


def count_raw(conn):

    return conn.execute(
        """
        SELECT COUNT(*)
        FROM raw.commodity_prices_raw
        """
    ).fetchone()[0]


def test_etf_ingestion_e2e():

    alpaca_key = (
        env.get("ALPACA_API_KEY") or ""
    ).strip()

    alpaca_secret = (
        env.get("ALPACA_SECRET_KEY") or ""
    ).strip()

    tiingo_key = (
        env.get("TIINGO_API_KEY") or ""
    ).strip()

    assert alpaca_key, "Missing Alpaca API key"
    assert alpaca_secret, "Missing Alpaca secret key"
    assert tiingo_key, "Missing Tiingo API key"

    alpaca_cap = int(
        env.get("ALPACA_DAILY_CAP") or "1000"
    )

    tiingo_cap = int(
        env.get("TIINGO_DAILY_CAP") or "450"
    )

    all_records = []

    with connect_db() as conn:

        raw_before = count_raw(conn)

        print("\n===== ETF INGESTION E2E =====")
        print("RAW before:", raw_before)

        # STEP 1: Fetch real market data
        for symbol in SYMBOLS:

            records = fetch_etf_series(
                conn=conn,
                symbol=symbol,
                alpaca_api_key=alpaca_key,
                alpaca_secret_key=alpaca_secret,
                tiingo_api_key=tiingo_key,
                start=START,
                end=END,
                alpaca_daily_cap=alpaca_cap,
                tiingo_daily_cap=tiingo_cap,
            )

            assert records, f"No data for {symbol}"

            for record in records:

                assert record["symbol"] == symbol
                assert record["feed_type"] == "etf"
                assert record["interval"] == "1h"

                assert record["source"] in (
                    "alpaca",
                    "tiingo",
                )

            all_records.extend(records)

            print("\nSymbol:", symbol)
            print("Ticker:", ASSETS[symbol]["alpaca"])
            print("Source:", records[0]["source"])
            print("Fetched:", len(records))

        # STEP 2: Insert real data into RAW
        inserted = upsert_raw_prices(
            conn,
            all_records,
        )

        # STEP 3: Check idempotency
        duplicate_inserted = upsert_raw_prices(
            conn,
            all_records,
        )

        raw_after = count_raw(conn)

        assert duplicate_inserted == 0

        print("\n===== INSERT SUMMARY =====")
        print("Fetched:", len(all_records))
        print("Inserted:", inserted)
        print("Duplicate insert:", duplicate_inserted)
        print("RAW before:", raw_before)
        print("RAW after:", raw_after)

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
    print("ETF INGESTION: SUCCESS")
