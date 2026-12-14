
import os
from datetime import datetime, timezone

import psycopg
import pytest
from dotenv import dotenv_values

from ingestion.loader import upsert_raw_prices


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_M1_DB_TESTS") != "1",
    reason="Local database integration test",
)

env = dotenv_values(".env", encoding="utf-8-sig")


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


MOCK_RECORD = {
    "symbol": "GOLD",
    "feed_type": "etf",
    "source": "alpaca",
    "interval": "1h",
    "ts_utc": datetime(
    2000, 1, 5, 15,
    tzinfo=timezone.utc,

    ),
    "open": 400.0,
    "high": 405.0,
    "low": 398.0,
    "close": 403.0,
    "volume": 15000.0,
    "raw_payload": {
        "test": "member_1_integration",
        "o": 400.0,
        "h": 405.0,
        "l": 398.0,
        "c": 403.0,
        "v": 15000,
    },
}


def count_records(conn):

    row = conn.execute(
        """
        SELECT COUNT(*)
        FROM raw.commodity_prices_raw
        WHERE symbol = %s
          AND interval = %s
          AND ts_utc = %s
        """,
        (
            MOCK_RECORD["symbol"],
            MOCK_RECORD["interval"],
            MOCK_RECORD["ts_utc"],
        ),
    ).fetchone()

    return row[0]


@pytest.fixture
def db():

    with connect_db() as conn:

        # Ensure test does not overlap existing data
        assert count_records(conn) == 0, (
            "Test timestamp already contains data"
        )

        # All test changes are rolled back
        with conn.transaction(force_rollback=True):

            yield conn

        # Verify rollback
        assert count_records(conn) == 0


# TEST 1: Insert into real database
def test_raw_insert(db):

    inserted = upsert_raw_prices(
        db, [MOCK_RECORD]
    )

    assert inserted == 1
    assert count_records(db) == 1

    print("\nInserted:", inserted)


# TEST 2: Idempotency
def test_raw_idempotency(db):

    first = upsert_raw_prices(
        db, [MOCK_RECORD]
    )

    second = upsert_raw_prices(
        db, [MOCK_RECORD]
    )

    assert first == 1
    assert second == 0
    assert count_records(db) == 1

    print("\nFirst insert:", first)
    print("Duplicate insert:", second)


# TEST 3: Different providers
def test_raw_different_sources(db):

    alpaca_record = MOCK_RECORD.copy()

    tiingo_record = {
        **MOCK_RECORD,
        "source": "tiingo",
    }

    inserted = upsert_raw_prices(
        db,
        [alpaca_record, tiingo_record],
    )

    assert inserted == 2
    assert count_records(db) == 2


# TEST 4: Separate spot and ETF feeds
def test_raw_different_feeds(db):

    etf_record = {
        **MOCK_RECORD,
        "source": "tiingo",
        "feed_type": "etf",
    }

    spot_record = {
        **MOCK_RECORD,
        "source": "tiingo",
        "feed_type": "spot",
        "open": 3900.0,
        "high": 3910.0,
        "low": 3890.0,
        "close": 3905.0,
        "volume": None,
        "raw_payload": {
            "test": "spot_integration",
        },
    }

    inserted = upsert_raw_prices(
        db,
        [etf_record, spot_record],
    )

    assert inserted == 2
    assert count_records(db) == 2


# TEST 5: Preserve JSONB payload
def test_raw_jsonb(db):

    upsert_raw_prices(
        db, [MOCK_RECORD]
    )

    row = db.execute(
        """
        SELECT raw_payload
        FROM raw.commodity_prices_raw
        WHERE symbol = %s
          AND feed_type = %s
          AND source = %s
          AND interval = %s
          AND ts_utc = %s
        """,
        (
            MOCK_RECORD["symbol"],
            MOCK_RECORD["feed_type"],
            MOCK_RECORD["source"],
            MOCK_RECORD["interval"],
            MOCK_RECORD["ts_utc"],
        ),
    ).fetchone()

    assert row is not None
    assert row[0] == MOCK_RECORD["raw_payload"]


# TEST 6: Nullable volume
def test_raw_null_volume(db):

    record = {
        **MOCK_RECORD,
        "volume": None,
    }

    inserted = upsert_raw_prices(
        db, [record]
    )

    assert inserted == 1

    row = db.execute(
        """
        SELECT volume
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

    assert row is not None
    assert row[0] is None
