
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import httpx
import pytest

from ingestion.fetcher import (
    fetch_etf_series,
    DataUnavailableError,
)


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
    "raw_payload": {},
}

TIINGO_RECORD = {
    **MOCK_RECORD,
    "source": "tiingo",
}


def run_fetcher():

    return fetch_etf_series(
        conn=Mock(),
        symbol="GOLD",
        alpaca_api_key="test_key",
        alpaca_secret_key="test_secret",
        tiingo_api_key="test_tiingo_key",
        start="2026-01-01",
        end="2026-01-10",
    )


# TEST 1: Primary provider success
def test_primary_success():

    with (
        patch(
            "ingestion.fetcher.fetch_alpaca_series",
            return_value=[MOCK_RECORD],
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series"
        ) as fallback,
    ):

        records = run_fetcher()

    assert records[0]["source"] == "alpaca"
    fallback.assert_not_called()


# TEST 2: Primary timeout
def test_fallback_on_timeout():

    with (
        patch(
            "ingestion.fetcher.fetch_alpaca_series",
            side_effect=httpx.ReadTimeout("Timeout"),
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series",
            return_value=[TIINGO_RECORD],
        ) as fallback,
    ):

        records = run_fetcher()

    assert records[0]["source"] == "tiingo"
    fallback.assert_called_once()

    assert fallback.call_args.kwargs[
        "feed_type"
    ] == "etf"


# TEST 3: Primary quota exhausted
def test_fallback_on_quota():

    def primary(**kwargs):
        kwargs["before_request"]()
        return [MOCK_RECORD]

    def secondary(**kwargs):
        kwargs["before_request"]()
        return [TIINGO_RECORD]

    with (
        patch(
            "ingestion.fetcher.check_and_increment_quota",
            side_effect=[False, True],
        ) as quota,
        patch(
            "ingestion.fetcher.fetch_alpaca_series",
            side_effect=primary,
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series",
            side_effect=secondary,
        ),
    ):

        records = run_fetcher()

    assert records[0]["source"] == "tiingo"
    assert quota.call_count == 2


# TEST 4: HTTP rate limit
def test_fallback_on_http_429():

    request = httpx.Request(
        "GET",
        "https://example.com",
    )

    response = httpx.Response(
        429,
        request=request,
    )

    error = httpx.HTTPStatusError(
        "Rate limited",
        request=request,
        response=response,
    )

    with (
        patch(
            "ingestion.fetcher.fetch_alpaca_series",
            side_effect=error,
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series",
            return_value=[TIINGO_RECORD],
        ),
    ):

        records = run_fetcher()

    assert records[0]["source"] == "tiingo"


# TEST 5: Primary empty
def test_fallback_on_empty_data():

    with (
        patch(
            "ingestion.fetcher.fetch_alpaca_series",
            return_value=[],
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series",
            return_value=[TIINGO_RECORD],
        ),
    ):

        records = run_fetcher()

    assert records[0]["source"] == "tiingo"


# TEST 6: Both providers fail
def test_both_providers_failed():

    with (
        patch(
            "ingestion.fetcher.fetch_alpaca_series",
            side_effect=httpx.ReadTimeout("Timeout"),
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series",
            side_effect=httpx.ReadTimeout("Timeout"),
        ),
    ):

        with pytest.raises(DataUnavailableError):
            run_fetcher()


# TEST 7: Both providers quota exhausted
def test_both_quotas_exhausted():

    def connector(**kwargs):
        kwargs["before_request"]()
        return []

    with (
        patch(
            "ingestion.fetcher.check_and_increment_quota",
            return_value=False,
        ),
        patch(
            "ingestion.fetcher.fetch_alpaca_series",
            side_effect=connector,
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series",
            side_effect=connector,
        ),
    ):

        with pytest.raises(DataUnavailableError):
            run_fetcher()


# TEST 8: Both providers return no data
def test_both_empty():

    with (
        patch(
            "ingestion.fetcher.fetch_alpaca_series",
            return_value=[],
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series",
            return_value=[],
        ),
    ):

        assert run_fetcher() == []


# TEST 9: Primary succeeds when Tiingo key is omitted
def test_etf_primary_success_without_tiingo_key():

    with (
        patch(
            "ingestion.fetcher.fetch_alpaca_series",
            return_value=[MOCK_RECORD],
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series"
        ) as fallback,
        patch(
            "ingestion.fetcher.check_and_increment_quota"
        ) as quota,
    ):

        records = fetch_etf_series(
            conn=Mock(),
            symbol="GOLD",
            alpaca_api_key="test_key",
            alpaca_secret_key="test_secret",
            tiingo_api_key="",
            start="2026-01-01",
            end="2026-01-10",
        )

    assert records == [MOCK_RECORD]
    fallback.assert_not_called()
    quota.assert_not_called()


# TEST 10: Primary fails without Tiingo key raises DataUnavailableError cleanly
def test_etf_primary_fails_without_tiingo_key():

    with (
        patch(
            "ingestion.fetcher.fetch_alpaca_series",
            side_effect=httpx.ReadTimeout("Timeout"),
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series"
        ) as fallback,
        patch(
            "ingestion.fetcher.check_and_increment_quota"
        ) as quota,
    ):

        with pytest.raises(DataUnavailableError):
            fetch_etf_series(
                conn=Mock(),
                symbol="GOLD",
                alpaca_api_key="test_key",
                alpaca_secret_key="test_secret",
                tiingo_api_key="   ",
                start="2026-01-01",
                end="2026-01-10",
            )

    fallback.assert_not_called()
    quota.assert_not_called()


# TEST 11: Primary empty without Tiingo key skips fallback cleanly
def test_etf_primary_empty_without_tiingo_key():

    with (
        patch(
            "ingestion.fetcher.fetch_alpaca_series",
            return_value=[],
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series"
        ) as fallback,
        patch(
            "ingestion.fetcher.check_and_increment_quota"
        ) as quota,
    ):

        records = fetch_etf_series(
            conn=Mock(),
            symbol="GOLD",
            alpaca_api_key="test_key",
            alpaca_secret_key="test_secret",
            tiingo_api_key="",
            start="2026-01-01",
            end="2026-01-10",
        )

    assert records == []
    fallback.assert_not_called()
    quota.assert_not_called()
