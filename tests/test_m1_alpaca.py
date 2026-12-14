
from datetime import timezone
from unittest.mock import patch, Mock

from ingestion.connectors.alpaca import fetch_alpaca_series


def make_bar(timestamp):
    return {
        "t": timestamp,
        "o": 400.0,
        "h": 405.0,
        "l": 398.0,
        "c": 403.0,
        "v": 15000,
    }


def make_response(bars, next_token=None):
    response = Mock()

    response.json.return_value = {
        "bars": bars,
        "next_page_token": next_token,
    }

    return response


# TEST 1: Data normalization
def test_normalization():
    response = make_response([
        make_bar("2026-01-05T15:00:00Z")
    ])

    with patch(
        "ingestion.connectors.alpaca.httpx.get",
        return_value=response,
    ):
        records = fetch_alpaca_series(
            "GOLD", "test_key", "test_secret"
        )

    assert len(records) == 1

    record = records[0]

    assert record["symbol"] == "GOLD"
    assert record["feed_type"] == "etf"
    assert record["source"] == "alpaca"
    assert record["interval"] == "1h"
    assert record["ts_utc"].tzinfo == timezone.utc

    assert record["open"] == 400.0
    assert record["high"] == 405.0
    assert record["low"] == 398.0
    assert record["close"] == 403.0
    assert record["volume"] == 15000.0

    assert "raw_payload" in record


# TEST 2: Pagination
def test_pagination():
    page_1 = make_response(
        [make_bar("2026-01-05T15:00:00Z")],
        "page_2",
    )

    page_2 = make_response(
        [make_bar("2026-01-05T16:00:00Z")]
    )

    quota = Mock(return_value=True)

    with patch(
        "ingestion.connectors.alpaca.httpx.get",
        side_effect=[page_1, page_2],
    ) as mock_get:

        records = fetch_alpaca_series(
            "GOLD",
            "test_key",
            "test_secret",
            before_request=quota,
        )

    assert len(records) == 2
    assert mock_get.call_count == 2
    assert quota.call_count == 2

    second_call = mock_get.call_args_list[1]
    assert second_call.kwargs["params"]["page_token"] == "page_2"


# TEST 3: Quota exceeded
def test_quota_exceeded():
    with patch(
        "ingestion.connectors.alpaca.httpx.get"
    ) as mock_get:

        try:
            fetch_alpaca_series(
                "OIL",
                "test_key",
                "test_secret",
                before_request=lambda: False,
            )

        except RuntimeError as error:
            assert "quota" in str(error).lower()

        else:
            raise AssertionError("Quota guard failed")

        mock_get.assert_not_called()


# TEST 4: ETF symbol mapping
def test_symbol_mapping():
    symbols = {
        "GOLD": "GLD",
        "OIL": "USO",
        "NATGAS": "UNG",
    }

    for symbol, ticker in symbols.items():

        with patch(
            "ingestion.connectors.alpaca.httpx.get",
            return_value=make_response([]),
        ) as mock_get:

            fetch_alpaca_series(
                symbol, "test_key", "test_secret"
            )

            url = mock_get.call_args.args[0]

            assert f"/{ticker}/bars" in url


# TEST 5: Invalid symbol
def test_invalid_symbol():
    with patch(
        "ingestion.connectors.alpaca.httpx.get"
    ) as mock_get:

        try:
            fetch_alpaca_series(
                "INVALID", "test_key", "test_secret"
            )

        except ValueError:
            pass

        else:
            raise AssertionError("Invalid symbol accepted")

        mock_get.assert_not_called()


if __name__ == "__main__":

    tests = [
        test_normalization,
        test_pagination,
        test_quota_exceeded,
        test_symbol_mapping,
        test_invalid_symbol,
    ]

    print("===== MEMBER 1: ALPACA UNIT TEST =====")

    for test in tests:
        test()
        print(f"[PASS] {test.__name__}")

    print(f"\nSUCCESS: {len(tests)}/{len(tests)} tests passed")
