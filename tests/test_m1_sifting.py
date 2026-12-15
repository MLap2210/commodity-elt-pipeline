
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import pytest

from ingestion.connectors.sifting import (
    fetch_sifting_series,
)


TIMESTAMP = int(
    datetime(
        2026, 12, 1, 10,
        tzinfo=timezone.utc,
    ).timestamp() * 1000
)

MOCK_BAR = {
    "t": TIMESTAMP,
    "o": 3900.0,
    "h": 3910.0,
    "l": 3890.0,
    "c": 3905.0,
    "v": 1500,
}


def make_response(
    rows,
    ticker="XAUUSD",
    next_cursor=None,
):

    response = Mock()

    response.json.return_value = {
        "data": rows,
        "meta": {
            "symbol": ticker,
            "interval": "1h",
            "next_cursor": next_cursor,
        },
    }

    return response


def run_fetcher(symbol="GOLD", **kwargs):

    return fetch_sifting_series(
        symbol=symbol,
        api_key="test_key",
        start="2026-12-01",
        end="2026-12-02",
        **kwargs,
    )


# TEST 1: Data normalization
def test_sifting_normalization():

    with patch(
        "ingestion.connectors.sifting.httpx.get",
        return_value=make_response([MOCK_BAR]),
    ):

        records = run_fetcher()

    assert len(records) == 1

    record = records[0]

    assert record["symbol"] == "GOLD"
    assert record["feed_type"] == "spot"
    assert record["source"] == "sifting"
    assert record["interval"] == "1h"
    assert record["ts_utc"].tzinfo == timezone.utc

    assert record["open"] == 3900.0
    assert record["high"] == 3910.0
    assert record["low"] == 3890.0
    assert record["close"] == 3905.0
    assert record["volume"] == 1500.0
    assert record["raw_payload"] == MOCK_BAR


# TEST 2: Spot ticker mapping
@pytest.mark.parametrize(
    "symbol,ticker",
    [
        ("GOLD", "XAUUSD"),
        ("OIL", "WTIUSD"),
        ("NATGAS", "NATGAS"),
    ],
)
def test_sifting_mapping(symbol, ticker):

    with patch(
        "ingestion.connectors.sifting.httpx.get",
        return_value=make_response([], ticker),
    ) as mock_get:

        run_fetcher(symbol)

    url = mock_get.call_args.args[0]

    assert f"/commodities/{ticker}/bars" in url


# TEST 3: Pagination
def test_sifting_pagination():

    bar_2 = {
        **MOCK_BAR,
        "t": TIMESTAMP + 3600000,
    }

    page_1 = make_response(
        [MOCK_BAR],
        next_cursor="page_2",
    )

    page_2 = make_response([bar_2])

    quota = Mock(return_value=True)

    with patch(
        "ingestion.connectors.sifting.httpx.get",
        side_effect=[page_1, page_2],
    ) as mock_get:

        records = run_fetcher(
            before_request=quota
        )

    assert len(records) == 2
    assert mock_get.call_count == 2
    assert quota.call_count == 2

    second_call = mock_get.call_args_list[1]

    assert (
        second_call.kwargs["params"]["cursor"]
        == "page_2"
    )


# TEST 4: Quota blocked
def test_sifting_quota_blocked():

    with patch(
        "ingestion.connectors.sifting.httpx.get"
    ) as mock_get:

        with pytest.raises(
            RuntimeError,
            match="quota",
        ):

            run_fetcher(
                before_request=lambda: False
            )

        mock_get.assert_not_called()


# TEST 5: Invalid OHLC
def test_sifting_invalid_ohlc():

    bad_bar = {
        **MOCK_BAR,
        "c": -100,
    }

    with patch(
        "ingestion.connectors.sifting.httpx.get",
        return_value=make_response([bad_bar]),
    ):

        with pytest.raises(
            ValueError,
            match="OHLC",
        ):

            run_fetcher()


# TEST 6: Duplicate timestamps
def test_sifting_duplicate():

    with patch(
        "ingestion.connectors.sifting.httpx.get",
        return_value=make_response(
            [MOCK_BAR, MOCK_BAR]
        ),
    ):

        with pytest.raises(
            ValueError,
            match="Duplicate",
        ):

            run_fetcher()


# TEST 7: Preserve nullable volume
def test_sifting_null_volume():

    bar = {
        **MOCK_BAR,
        "v": None,
    }

    with patch(
        "ingestion.connectors.sifting.httpx.get",
        return_value=make_response([bar]),
    ):

        records = run_fetcher()

    assert records[0]["volume"] is None


# TEST 8: Wrong ticker
def test_sifting_wrong_ticker():

    with patch(
        "ingestion.connectors.sifting.httpx.get",
        return_value=make_response(
            [MOCK_BAR],
            ticker="WTIUSD",
        ),
    ):

        with pytest.raises(
            ValueError,
            match="ticker",
        ):

            run_fetcher()


# TEST 9: Repeated cursor
def test_sifting_repeated_cursor():

    page_1 = make_response(
        [],
        next_cursor="same_cursor",
    )

    page_2 = make_response(
        [],
        next_cursor="same_cursor",
    )

    with patch(
        "ingestion.connectors.sifting.httpx.get",
        side_effect=[page_1, page_2],
    ):

        with pytest.raises(
            RuntimeError,
            match="Repeated",
        ):

            run_fetcher()


# TEST 10: Inconsistent OHLC is skipped with warning
def test_sifting_skips_inconsistent_ohlc(caplog):

    inconsistent_bar = {
        **MOCK_BAR,
        "l": 2010.0,
        "h": 2005.0,
    }
    valid_bar = {
        **MOCK_BAR,
        "t": MOCK_BAR["t"] + 3600000,
    }

    with patch(
        "ingestion.connectors.sifting.httpx.get",
        return_value=make_response([inconsistent_bar, valid_bar]),
    ):
        with caplog.at_level("WARNING"):
            records = run_fetcher()

    assert len(records) == 1
    assert "Skipping inconsistent Sifting OHLC bar" in caplog.text


# TEST 11: All inconsistent OHLC bars in window must not return empty silently
def test_sifting_all_inconsistent_ohlc_raises():

    bad_bar_1 = {
        **MOCK_BAR,
        "l": 2010.0,
        "h": 2005.0,
    }
    bad_bar_2 = {
        **MOCK_BAR,
        "t": MOCK_BAR["t"] + 3600000,
        "l": 3950.0,
        "h": 3900.0,
    }

    with patch(
        "ingestion.connectors.sifting.httpx.get",
        return_value=make_response([bad_bar_1, bad_bar_2]),
    ):
        with pytest.raises(
            ValueError,
            match="invalid/inconsistent",
        ):
            run_fetcher()
