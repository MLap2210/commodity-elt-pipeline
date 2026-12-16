
from datetime import timezone
from unittest.mock import Mock, patch

import pytest

from ingestion.connectors.fallback_provider import (
    fetch_fallback_series,
)


MOCK_BAR = {
    "date": "2026-01-05T15:00:00Z",
    "open": 400.0,
    "high": 405.0,
    "low": 398.0,
    "close": 403.0,
    "volume": 15000,
}


def make_response(rows):

    response = Mock()
    response.json.return_value = rows

    return response


# TEST 1: Data normalization
def test_tiingo_normalization():

    with patch(
        "ingestion.connectors.fallback_provider.httpx.get",
        return_value=make_response([MOCK_BAR]),
    ):

        records = fetch_fallback_series(
            "GOLD",
            feed_type="etf",
            tiingo_api_key="test_key",
        )

    assert len(records) == 1

    record = records[0]

    assert record["symbol"] == "GOLD"
    assert record["feed_type"] == "etf"
    assert record["source"] == "tiingo"
    assert record["interval"] == "1h"
    assert record["ts_utc"].tzinfo == timezone.utc

    assert record["open"] == 400.0
    assert record["high"] == 405.0
    assert record["low"] == 398.0
    assert record["close"] == 403.0
    assert record["volume"] == 15000.0


# TEST 2: ETF ticker mapping
@pytest.mark.parametrize(
    "symbol,ticker",
    [
        ("GOLD", "GLD"),
        ("OIL", "USO"),
        ("NATGAS", "UNG"),
    ],
)
def test_tiingo_mapping(symbol, ticker):

    with patch(
        "ingestion.connectors.fallback_provider.httpx.get",
        return_value=make_response([]),
    ) as mock_get:

        fetch_fallback_series(
            symbol,
            feed_type="etf",
            tiingo_api_key="test_key",
        )

    url = mock_get.call_args.args[0]

    assert f"/iex/{ticker}/prices" in url


# TEST 3: Prevent mixing Spot and ETF
@pytest.mark.parametrize(
    "symbol",
    ["OIL", "NATGAS"],
)
def test_prevent_feed_mixing(symbol):

    with patch(
        "ingestion.connectors.fallback_provider.httpx.get"
    ) as mock_get:

        with pytest.raises(ValueError):

            fetch_fallback_series(
                symbol,
                feed_type="spot",
                tiingo_api_key="test_key",
            )

        mock_get.assert_not_called()


# TEST 4: Quota protection
def test_tiingo_quota_blocked():

    with patch(
        "ingestion.connectors.fallback_provider.httpx.get"
    ) as mock_get:

        with pytest.raises(RuntimeError, match="quota"):

            fetch_fallback_series(
                "GOLD",
                feed_type="etf",
                tiingo_api_key="test_key",
                before_request=lambda: False,
            )

        mock_get.assert_not_called()


# TEST 5: Date range and quota callback
def test_tiingo_request_parameters():

    quota = Mock(return_value=True)

    with patch(
        "ingestion.connectors.fallback_provider.httpx.get",
        return_value=make_response([MOCK_BAR]),
    ) as mock_get:

        fetch_fallback_series(
            "GOLD",
            feed_type="etf",
            tiingo_api_key="test_key",
            start="2026-01-01",
            end="2026-01-10",
            before_request=quota,
        )

    params = mock_get.call_args.kwargs["params"]

    assert params["startDate"] == "2026-01-01"
    assert params["endDate"] == "2026-01-09"
    assert params["resampleFreq"] == "1hour"

    quota.assert_called_once()


# TEST 6: Reject duplicate timestamps
def test_tiingo_duplicate_timestamp():

    with patch(
        "ingestion.connectors.fallback_provider.httpx.get",
        return_value=make_response([MOCK_BAR, MOCK_BAR]),
    ):

        with pytest.raises(ValueError, match="Duplicate"):

            fetch_fallback_series(
                "GOLD",
                feed_type="etf",
                tiingo_api_key="test_key",
            )


# TEST 7: Reject invalid prices
def test_tiingo_invalid_price():

    bad_bar = {**MOCK_BAR, "close": -100}

    with patch(
        "ingestion.connectors.fallback_provider.httpx.get",
        return_value=make_response([bad_bar]),
    ):

        with pytest.raises(ValueError, match="OHLC"):

            fetch_fallback_series(
                "GOLD",
                feed_type="etf",
                tiingo_api_key="test_key",
            )
