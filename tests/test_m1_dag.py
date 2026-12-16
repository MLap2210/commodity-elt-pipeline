"""Unit tests for Member 1 Airflow DAG task (extract_and_load_raw)."""

from __future__ import annotations

import importlib.util
import sys
import types
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

DAG_PATH = Path(__file__).resolve().parent.parent / "airflow" / "dags" / "commodity_elt_dag.py"


def _load_dag_module(monkeypatch):
    """Load airflow/dags/commodity_elt_dag.py with lightweight Airflow stubs if needed."""
    airflow_mod = types.ModuleType("airflow")
    operators_mod = types.ModuleType("airflow.operators")
    python_op_mod = types.ModuleType("airflow.operators.python")

    class DummyDAG:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    class DummyPythonOperator:
        def __init__(self, *args, **kwargs):
            pass

        def __rshift__(self, other):
            return other

    airflow_mod.DAG = DummyDAG
    python_op_mod.PythonOperator = DummyPythonOperator
    operators_mod.python = python_op_mod
    airflow_mod.operators = operators_mod

    monkeypatch.setitem(sys.modules, "airflow", airflow_mod)
    monkeypatch.setitem(sys.modules, "airflow.operators", operators_mod)
    monkeypatch.setitem(sys.modules, "airflow.operators.python", python_op_mod)

    spec = importlib.util.spec_from_file_location("commodity_elt_dag_under_test", DAG_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _make_mock_conn():
    conn = MagicMock()
    conn.__enter__.return_value = conn
    conn.__exit__.return_value = False
    return conn


def test_dag_future_end_dt_clamped_and_missing_tiingo_allowed(monkeypatch):
    dag_mod = _load_dag_module(monkeypatch)

    monkeypatch.setenv("ALPACA_API_KEY", "alpaca_k")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "alpaca_s")
    monkeypatch.setenv("SIFTING_API_KEY", "sifting_k")
    monkeypatch.delenv("TIINGO_API_KEY", raising=False)
    monkeypatch.delenv("M1_LOCAL_DB", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@neon.example/db")

    mock_conn = _make_mock_conn()
    mock_run = MagicMock(rows_loaded=0)
    future_end = datetime.now(timezone.utc) + timedelta(hours=6)

    with (
        patch("psycopg.connect", return_value=mock_conn) as pg_connect,
        patch("time.sleep"),
        patch("ingestion.run_log.track_pipeline_run", return_value=nullcontext(mock_run)),
        patch("ingestion.fetcher.fetch_spot_series", return_value=[]) as spot_fetch,
        patch("ingestion.fetcher.fetch_etf_series", return_value=[]) as etf_fetch,
    ):
        dag_mod.extract_and_load_raw(data_interval_end=future_end)

    pg_connect.assert_called_once_with(
        "postgresql://user:pass@neon.example/db",
        autocommit=True,
        connect_timeout=10,
    )
    assert "options" not in pg_connect.call_args.kwargs
    mock_conn.execute.assert_called_once_with("SET TIME ZONE 'UTC'")

    now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    assert spot_fetch.call_count == 3
    assert etf_fetch.call_count == 3
    for call in spot_fetch.call_args_list + etf_fetch.call_args_list:
        assert call.kwargs["tiingo_api_key"] == ""
        parsed_end = datetime.fromisoformat(call.kwargs["end"])
        assert parsed_end <= now_hour
        assert parsed_end >= now_hour - timedelta(hours=1)


def test_dag_local_db_mode_uses_postgres_container(monkeypatch):
    dag_mod = _load_dag_module(monkeypatch)

    monkeypatch.setenv("ALPACA_API_KEY", "alpaca_k")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "alpaca_s")
    monkeypatch.setenv("SIFTING_API_KEY", "sifting_k")
    monkeypatch.setenv("TIINGO_API_KEY", "tiingo_k")
    monkeypatch.setenv("M1_LOCAL_DB", "1")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@neon.example/db")
    monkeypatch.setenv("POSTGRES_DB", "commodity_elt")
    monkeypatch.setenv("POSTGRES_USER", "commodity")
    monkeypatch.setenv("POSTGRES_PASSWORD", "commodity")

    mock_conn = _make_mock_conn()
    mock_run = MagicMock(rows_loaded=0)
    past_end = datetime.now(timezone.utc) - timedelta(hours=2)

    with (
        patch("psycopg.connect", return_value=mock_conn) as pg_connect,
        patch("time.sleep"),
        patch("ingestion.run_log.track_pipeline_run", return_value=nullcontext(mock_run)),
        patch("ingestion.fetcher.fetch_spot_series", return_value=[]),
        patch("ingestion.fetcher.fetch_etf_series", return_value=[]),
    ):
        dag_mod.extract_and_load_raw(data_interval_end=past_end)

    pg_connect.assert_called_once_with(
        host="postgres",
        port=5432,
        dbname="commodity_elt",
        user="commodity",
        password="commodity",
        autocommit=True,
        connect_timeout=10,
    )
    assert "options" not in pg_connect.call_args.kwargs
    mock_conn.execute.assert_called_once_with("SET TIME ZONE 'UTC'")
