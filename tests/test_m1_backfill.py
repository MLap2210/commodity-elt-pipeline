
from datetime import date
from contextlib import nullcontext
from unittest.mock import Mock, patch

import pytest

from ingestion.backfill import (
    month_windows,
    run_backfill,
)
from ingestion.fetcher import DataUnavailableError
from ingestion.run_log import PipelineRun


SETTINGS = {
    "ALPACA_API_KEY": "test_key",
    "ALPACA_SECRET_KEY": "test_secret",
    "TIINGO_API_KEY": "test_tiingo",
    "SIFTING_API_KEY": "test_sifting",
}


MOCK_RECORD = {
    "symbol": "GOLD",
    "feed_type": "etf",
    "interval": "1h",
}


def test_month_windows():

    windows = list(
        month_windows(
            date(2026, 1, 15),
            date(2026, 3, 10),
        )
    )

    assert windows == [
        (date(2026, 1, 15), date(2026, 2, 1)),
        (date(2026, 2, 1), date(2026, 3, 1)),
        (date(2026, 3, 1), date(2026, 3, 10)),
    ]


def test_year_transition():

    windows = list(
        month_windows(
            date(2025, 12, 15),
            date(2026, 2, 1),
        )
    )

    assert len(windows) == 2

    assert windows[0][1] == date(2026, 1, 1)


def test_invalid_date_range():

    with pytest.raises(ValueError):

        list(
            month_windows(
                date(2026, 2, 1),
                date(2026, 1, 1),
            )
        )


def test_etf_backfill():

    run = PipelineRun(run_id=1)

    with (
        patch(
            "ingestion.backfill.track_pipeline_run",
            return_value=nullcontext(run),
        ),
        patch(
            "ingestion.backfill.fetch_etf_series",
            return_value=[MOCK_RECORD],
        ) as fetch,
        patch(
            "ingestion.backfill.upsert_raw_prices",
            return_value=1,
        ),
    ):

        inserted = run_backfill(
            conn=Mock(),
            feed_type="etf",
            start=date(2026, 1, 1),
            end=date(2026, 3, 1),
            settings=SETTINGS,
            symbols=["GOLD"],
            pause_seconds=0,
        )

    assert fetch.call_count == 2
    assert inserted == 2
    assert run.rows_loaded == 2


def test_spot_backfill():

    run = PipelineRun(run_id=1)

    record = {
        **MOCK_RECORD,
        "feed_type": "spot",
    }

    with (
        patch(
            "ingestion.backfill.track_pipeline_run",
            return_value=nullcontext(run),
        ),
        patch(
            "ingestion.backfill.fetch_spot_series",
            return_value=[record],
        ) as fetch,
        patch(
            "ingestion.backfill.upsert_raw_prices",
            return_value=1,
        ),
    ):

        inserted = run_backfill(
            conn=Mock(),
            feed_type="spot",
            start=date(2026, 8, 1),
            end=date(2026, 9, 1),
            settings=SETTINGS,
            symbols=["GOLD"],
            pause_seconds=0,
        )

    assert fetch.call_count == 1
    assert inserted == 1


def test_backfill_empty():

    run = PipelineRun(run_id=1)

    with (
        patch(
            "ingestion.backfill.track_pipeline_run",
            return_value=nullcontext(run),
        ),
        patch(
            "ingestion.backfill.fetch_etf_series",
            return_value=[],
        ),
        patch(
            "ingestion.backfill.upsert_raw_prices"
        ) as loader,
    ):

        with pytest.raises(DataUnavailableError):

            run_backfill(
                conn=Mock(),
                feed_type="etf",
                start=date(2026, 1, 1),
                end=date(2026, 2, 1),
                settings=SETTINGS,
                symbols=["GOLD"],
                pause_seconds=0,
            )

    loader.assert_not_called()


def test_partial_failure():

    run = PipelineRun(run_id=1)

    with (
        patch(
            "ingestion.backfill.track_pipeline_run",
            return_value=nullcontext(run),
        ),
        patch(
            "ingestion.backfill.fetch_etf_series",
            side_effect=[
                [MOCK_RECORD],
                DataUnavailableError("API failed"),
            ],
        ),
        patch(
            "ingestion.backfill.upsert_raw_prices",
            return_value=1,
        ),
    ):

        with pytest.raises(DataUnavailableError):

            run_backfill(
                conn=Mock(),
                feed_type="etf",
                start=date(2026, 1, 1),
                end=date(2026, 3, 1),
                settings=SETTINGS,
                symbols=["GOLD"],
                pause_seconds=0,
            )

    assert run.rows_loaded == 1
