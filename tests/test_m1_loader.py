
import json
from datetime import datetime, timezone
from unittest.mock import MagicMock

from ingestion.loader import upsert_raw_prices


MOCK_RECORD = {
    "symbol": "GOLD",
    "feed_type": "etf",
    "source": "alpaca",
    "interval": "1h",
    "ts_utc": datetime(
        2026, 1, 5, 15,
        tzinfo=timezone.utc,
    ),
    "open": 400.0,
    "high": 405.0,
    "low": 398.0,
    "close": 403.0,
    "volume": 15000.0,
    "raw_payload": {
        "o": 400.0,
        "h": 405.0,
        "l": 398.0,
        "c": 403.0,
        "v": 15000,
    },
}


def mock_connection(rowcount):

    conn = MagicMock()

    cursor = (
        conn.cursor.return_value
        .__enter__.return_value
    )

    cursor.rowcount = rowcount

    return conn, cursor


# TEST 1: Empty records
def test_loader_empty():

    conn = MagicMock()

    assert upsert_raw_prices(conn, []) == 0

    conn.cursor.assert_not_called()


# TEST 2: Insert records
def test_loader_insert():

    conn, cursor = mock_connection(1)

    result = upsert_raw_prices(
        conn, [MOCK_RECORD]
    )

    assert result == 1

    cursor.executemany.assert_called_once()


# TEST 3: Serialize raw payload
def test_loader_json_payload():

    conn, cursor = mock_connection(1)

    upsert_raw_prices(conn, [MOCK_RECORD])

    rows = cursor.executemany.call_args.args[1]

    payload = json.loads(rows[0][-1])

    assert payload == MOCK_RECORD["raw_payload"]


# TEST 4: Correct data mapping
def test_loader_data_mapping():

    conn, cursor = mock_connection(1)

    upsert_raw_prices(conn, [MOCK_RECORD])

    rows = cursor.executemany.call_args.args[1]

    row = rows[0]

    assert row[0] == "GOLD"
    assert row[1] == "etf"
    assert row[2] == "alpaca"
    assert row[3] == "1h"
    assert row[4] == MOCK_RECORD["ts_utc"]
    assert row[5] == 400.0
    assert row[6] == 405.0
    assert row[7] == 398.0
    assert row[8] == 403.0
    assert row[9] == 15000.0


# TEST 5: Duplicate records ignored
def test_loader_duplicate():

    conn, cursor = mock_connection(0)

    result = upsert_raw_prices(
        conn, [MOCK_RECORD]
    )

    assert result == 0


# TEST 6: Preserve missing volume
def test_loader_null_volume():

    conn, cursor = mock_connection(1)

    record = {
        **MOCK_RECORD,
        "volume": None,
    }

    upsert_raw_prices(conn, [record])

    rows = cursor.executemany.call_args.args[1]

    assert rows[0][9] is None


# TEST 7: Verify unique conflict key
def test_loader_conflict_key():

    conn, cursor = mock_connection(1)

    upsert_raw_prices(conn, [MOCK_RECORD])

    sql = cursor.executemany.call_args.args[0]

    normalized_sql = " ".join(sql.lower().split())

    assert (
        "on conflict ( symbol, feed_type, "
        "source, interval, ts_utc ) do nothing"
        in normalized_sql
    )


# TEST 8: Clamp negative rowcount (-1) to 0
def test_loader_negative_rowcount_clamped_to_zero():

    conn, _ = mock_connection(-1)

    result = upsert_raw_prices(
        conn, [MOCK_RECORD]
    )

    assert result == 0
