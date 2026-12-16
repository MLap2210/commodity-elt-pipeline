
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


def test_backfill_optional_tiingo_key():

    run = PipelineRun(run_id=1)
    settings_no_tiingo = {
        "ALPACA_API_KEY": "test_key",
        "ALPACA_SECRET_KEY": "test_secret",
        "SIFTING_API_KEY": "test_sifting",
    }

    with (
        patch(
            "ingestion.backfill.track_pipeline_run",
            return_value=nullcontext(run),
        ),
        patch(
            "ingestion.backfill.fetch_etf_series",
            return_value=[MOCK_RECORD],
        ) as fetch_etf,
        patch(
            "ingestion.backfill.upsert_raw_prices",
            return_value=1,
        ),
    ):

        inserted = run_backfill(
            conn=Mock(),
            feed_type="etf",
            start=date(2026, 1, 1),
            end=date(2026, 2, 1),
            settings=settings_no_tiingo,
            symbols=["GOLD"],
            pause_seconds=0,
        )

    assert inserted == 1
    assert fetch_etf.call_args.kwargs["tiingo_api_key"] == ""


def test_connect_database_prefers_database_url(monkeypatch):

    from ingestion.backfill import connect_database

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("M1_LOCAL_DB", raising=False)

    mock_conn = Mock()

    with patch(
        "ingestion.backfill.psycopg.connect",
        return_value=mock_conn,
    ) as pg_connect:

        conn = connect_database(
            {"DATABASE_URL": "postgresql://user:pass@neon.example/db?sslmode=require"}
        )

    assert conn is mock_conn
    pg_connect.assert_called_once_with(
        "postgresql://user:pass@neon.example/db?sslmode=require",
        autocommit=True,
        connect_timeout=10,
    )
    assert "options" not in pg_connect.call_args.kwargs
    mock_conn.execute.assert_called_once_with("SET TIME ZONE 'UTC'")


def test_connect_database_env_overrides_settings(monkeypatch):

    from ingestion.backfill import connect_database

    monkeypatch.setenv("DATABASE_URL", "postgresql://env:pass@neon.example/db")
    monkeypatch.delenv("M1_LOCAL_DB", raising=False)

    mock_conn = Mock()

    with patch(
        "ingestion.backfill.psycopg.connect",
        return_value=mock_conn,
    ) as pg_connect:

        connect_database(
            {"DATABASE_URL": "postgresql://file:pass@other.example/db"}
        )

    pg_connect.assert_called_once_with(
        "postgresql://env:pass@neon.example/db",
        autocommit=True,
        connect_timeout=10,
    )
    mock_conn.execute.assert_called_once_with("SET TIME ZONE 'UTC'")


def test_connect_database_local_db_mode(monkeypatch):

    from ingestion.backfill import connect_database

    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@neon.example/db")
    monkeypatch.setenv("M1_LOCAL_DB", "1")

    mock_conn = Mock()

    with patch(
        "ingestion.backfill.psycopg.connect",
        return_value=mock_conn,
    ) as pg_connect:

        connect_database(
            {
                "POSTGRES_DB": "commodity_elt",
                "POSTGRES_USER": "commodity",
                "POSTGRES_PASSWORD": "secret",
            }
        )

    pg_connect.assert_called_once_with(
        host="127.0.0.1",
        port=5433,
        dbname="commodity_elt",
        user="commodity",
        password="secret",
        autocommit=True,
        connect_timeout=5,
    )
    assert "options" not in pg_connect.call_args.kwargs
    mock_conn.execute.assert_called_once_with("SET TIME ZONE 'UTC'")
