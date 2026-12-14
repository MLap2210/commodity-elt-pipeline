"""Apache Airflow DAG orchestrating 3-layer PostgreSQL ELT for GOLD, NATGAS, and OIL.

Ownership split inside this DAG:
- `extract_and_load_raw`: Member 1 (Ingestion & Quota Guard)
- `run_cleaning_transform`, `refresh_marts`, `run_data_quality_checks`: Member 2 (ELT SQL)
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from airflow import DAG
from airflow.operators.python import PythonOperator


def extract_and_load_raw(**context) -> None:
    """Task 1 [Member 1]: Check quota -> pull spot (Sifting) & etf (Alpaca) 1h bars -> upsert raw."""
    # TODO [Member 1]:
    # 1. Read DATABASE_URL & API keys from os.environ.
    # 2. For symbol in ("GOLD", "NATGAS", "OIL"):
    #    - Spot feed (`feed_type="spot"`, 5m max from 2026-08-01):
    #      call check_and_increment_quota(provider="sifting"), fetch via fetch_sifting_series()
    #      (Tiingo xauusd fallback for GOLD spot if needed).
    #    - ETF feed (`feed_type="etf"`, USD/share from 2026-01-01):
    #      call check_and_increment_quota(provider="alpaca"), fetch via fetch_alpaca_series()
    #      (Tiingo IEX fallback if needed).
    #    - Upsert both feeds into raw.commodity_prices_raw via upsert_raw_prices().
    print("TODO [Member 1]: Run ingestion extract_and_load_raw")


def run_cleaning_transform(**context) -> None:
    """Task 2 [Member 2]: Execute transform/sql/01_clean_hourly.sql (raw -> clean)."""
    # TODO [Member 2]: Call transform.runner.run_sql_file("01_clean_hourly.sql")
    print("TODO [Member 2]: Run 01_clean_hourly.sql")


def refresh_marts(**context) -> None:
    """Task 3 [Member 2]: Execute transform/sql/02_build_marts.sql (clean -> mart 12h/D/W/M)."""
    # TODO [Member 2]: Call transform.runner.run_sql_file("02_build_marts.sql")
    print("TODO [Member 2]: Run 02_build_marts.sql")


def run_data_quality_checks(**context) -> None:
    """Task 4 [Member 2]: Execute transform/sql/03_quality_checks.sql and assert zero anomalies."""
    # TODO [Member 2]: Call transform.runner.run_sql_file("03_quality_checks.sql") and fail task on violation
    print("TODO [Member 2]: Run 03_quality_checks.sql")


default_args = {
    "owner": "data-engineering-team",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="commodity_elt_pipeline",
    description="Gold / NatGas / Oil 3-layer ELT (Raw -> Clean -> Mart)",
    default_args=default_args,
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    schedule="0 */12 * * *",
    catchup=False,
    tags=["elt", "commodities", "postgres"],
) as dag:
    t_extract = PythonOperator(
        task_id="extract_and_load_raw",
        python_callable=extract_and_load_raw,
    )
    t_clean = PythonOperator(
        task_id="run_cleaning_transform",
        python_callable=run_cleaning_transform,
    )
    t_mart = PythonOperator(
        task_id="refresh_marts",
        python_callable=refresh_marts,
    )
    t_dq = PythonOperator(
        task_id="run_data_quality_checks",
        python_callable=run_data_quality_checks,
    )

    t_extract >> t_clean >> t_mart >> t_dq
