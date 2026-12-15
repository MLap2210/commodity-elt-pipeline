
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import httpx
import pytest

from ingestion.fetcher import (
    fetch_spot_series,
    DataUnavailableError,
)


MOCK_RECORD = {
    "symbol": "GOLD",
    "feed_type": "spot",
    "source": "sifting",
    "interval": "1h",
    "ts_utc": datetime(
        2026, 12, 1, 10,
        tzinfo=timezone.utc,
    ),
    "open": 3900.0,
    "high": 3910.0,
    "low": 3890.0,
    "close": 3905.0,
    "volume": 1500.0,
    "raw_payload": {},
}


TIINGO_RECORD = {
    **MOCK_RECORD,
    "source": "tiingo",
    "volume": None,
}


def run_fetcher(symbol="GOLD"):

    return fetch_spot_series(
        conn=Mock(),
        symbol=symbol,
        sifting_api_key="test_sifting_key",
        tiingo_api_key="test_tiingo_key",
        start="2026-12-01",
        end="2026-12-05",
    )


# TEST 1: Primary provider success
def test_spot_primary_success():

    with (
        patch(
            "ingestion.fetcher.fetch_sifting_series",
            return_value=[MOCK_RECORD],
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series"
        ) as fallback,
    ):

        records = run_fetcher()

    assert records[0]["source"] == "sifting"
    assert records[0]["feed_type"] == "spot"

    fallback.assert_not_called()


# TEST 2: GOLD fallback on timeout
def test_gold_spot_fallback():

    with (
        patch(
            "ingestion.fetcher.fetch_sifting_series",
            side_effect=httpx.ReadTimeout("Timeout"),
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series",
            return_value=[TIINGO_RECORD],
        ) as fallback,
    ):

        records = run_fetcher()

    assert records[0]["source"] == "tiingo"
    assert records[0]["feed_type"] == "spot"

    assert fallback.call_args.kwargs[
        "symbol"
    ] == "GOLD"

    assert fallback.call_args.kwargs[
        "feed_type"
    ] == "spot"


# TEST 3: GOLD fallback on quota exhaustion
def test_spot_fallback_on_quota():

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
            "ingestion.fetcher.fetch_sifting_series",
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

    assert quota.call_args_list[0].kwargs[
        "provider"
    ] == "sifting"

    assert quota.call_args_list[1].kwargs[
        "provider"
    ] == "tiingo"


# TEST 4: No incompatible fallback
@pytest.mark.parametrize(
    "symbol",
    ["OIL", "NATGAS"],
)
def test_no_incompatible_fallback(symbol):

    with (
        patch(
            "ingestion.fetcher.fetch_sifting_series",
            side_effect=httpx.ReadTimeout("Timeout"),
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series"
        ) as fallback,
    ):

        with pytest.raises(DataUnavailableError):

            run_fetcher(symbol)

        fallback.assert_not_called()


# TEST 5: Both GOLD providers fail
def test_spot_both_providers_failed():

    with (
        patch(
            "ingestion.fetcher.fetch_sifting_series",
            side_effect=httpx.ReadTimeout("Timeout"),
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series",
            side_effect=httpx.ReadTimeout("Timeout"),
        ),
    ):

        with pytest.raises(DataUnavailableError):

            run_fetcher()


# TEST 6: GOLD empty primary response
def test_spot_empty_primary():

    with (
        patch(
            "ingestion.fetcher.fetch_sifting_series",
            return_value=[],
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series",
            return_value=[TIINGO_RECORD],
        ),
    ):

        records = run_fetcher()

    assert records[0]["source"] == "tiingo"


# TEST 7: Both GOLD providers empty
def test_spot_both_empty():

    with (
        patch(
            "ingestion.fetcher.fetch_sifting_series",
            return_value=[],
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series",
            return_value=[],
        ),
    ):

        assert run_fetcher() == []


# TEST 8: Non-GOLD empty response
@pytest.mark.parametrize(
    "symbol",
    ["OIL", "NATGAS"],
)
def test_spot_empty_without_fallback(symbol):

    with (
        patch(
            "ingestion.fetcher.fetch_sifting_series",
            return_value=[],
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series"
        ) as fallback,
    ):

        assert run_fetcher(symbol) == []

    fallback.assert_not_called()


# TEST 9: Spot primary succeeds when Tiingo key is omitted
def test_spot_primary_success_without_tiingo_key():

    with (
        patch(
            "ingestion.fetcher.fetch_sifting_series",
            return_value=[MOCK_RECORD],
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series"
        ) as fallback,
        patch(
            "ingestion.fetcher.check_and_increment_quota"
        ) as quota,
    ):

        records = fetch_spot_series(
            conn=Mock(),
            symbol="GOLD",
            sifting_api_key="test_sifting_key",
            tiingo_api_key="",
            start="2026-12-01",
            end="2026-12-05",
        )

    assert records == [MOCK_RECORD]
    fallback.assert_not_called()
    quota.assert_not_called()


# TEST 10: GOLD Spot primary failure without Tiingo key raises DataUnavailableError cleanly
def test_gold_spot_fails_without_tiingo_key():

    with (
        patch(
            "ingestion.fetcher.fetch_sifting_series",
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
            fetch_spot_series(
                conn=Mock(),
                symbol="GOLD",
                sifting_api_key="test_sifting_key",
                tiingo_api_key="",
                start="2026-12-01",
                end="2026-12-05",
            )

    fallback.assert_not_called()
    quota.assert_not_called()


# TEST 11: GOLD Spot empty primary without Tiingo key skips fallback cleanly
def test_gold_spot_empty_without_tiingo_key():

    with (
        patch(
            "ingestion.fetcher.fetch_sifting_series",
            return_value=[],
        ),
        patch(
            "ingestion.fetcher.fetch_fallback_series"
        ) as fallback,
        patch(
            "ingestion.fetcher.check_and_increment_quota"
        ) as quota,
    ):

        records = fetch_spot_series(
            conn=Mock(),
            symbol="GOLD",
            sifting_api_key="test_sifting_key",
            tiingo_api_key="   ",
            start="2026-12-01",
            end="2026-12-05",
        )

    assert records == []
    fallback.assert_not_called()
    quota.assert_not_called()
