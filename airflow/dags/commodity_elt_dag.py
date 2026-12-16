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
    """Task 1: Fetch dual-feed data and load PostgreSQL RAW."""

    import os
    import time
    import logging
    from datetime import datetime, timedelta, timezone

    import psycopg

    from ingestion.config import ASSETS
    from ingestion.fetcher import (
        fetch_etf_series,
        fetch_spot_series,
    )
    from ingestion.loader import upsert_raw_prices
    from ingestion.run_log import track_pipeline_run

    logger = logging.getLogger(__name__)

    # 1. Determine ingestion window
    now_hour = datetime.now(timezone.utc).replace(
        minute=0,
        second=0,
        microsecond=0,
    )
    end_dt = context["data_interval_end"].astimezone(
        timezone.utc
    ).replace(
        minute=0,
        second=0,
        microsecond=0,
    )
    end_dt = min(end_dt, now_hour)

    start_dt = end_dt - timedelta(hours=48)

    start = start_dt.isoformat()
    end = end_dt.isoformat()

    # 2. Read API configuration
    alpaca_key = os.environ["ALPACA_API_KEY"]
    alpaca_secret = os.environ["ALPACA_SECRET_KEY"]
    sifting_key = os.environ["SIFTING_API_KEY"]
    tiingo_key = os.getenv("TIINGO_API_KEY", "").strip()

    alpaca_cap = int(
        os.getenv("ALPACA_DAILY_CAP", "1000")
    )

    sifting_cap = min(
        300,
        int(os.getenv("SIFTING_DAILY_CAP", "300")),
    )

    tiingo_cap = int(
        os.getenv("TIINGO_DAILY_CAP", "450")
    )

    # 3. Select database
    db_options = {
        "autocommit": True,
        "connect_timeout": 10,
    }

    if os.getenv("M1_LOCAL_DB", "").strip() == "1":

        # Local Docker PostgreSQL
        conn = psycopg.connect(
            host="postgres",
            port=5432,
            dbname=os.getenv(
                "POSTGRES_DB", "commodity_elt"
            ),
            user=os.getenv(
                "POSTGRES_USER", "commodity"
            ),
            password=os.getenv(
                "POSTGRES_PASSWORD", "commodity"
            ),
            **db_options,
        )

    else:

        # Shared database configured by the team
        conn = psycopg.connect(
            os.environ["DATABASE_URL"].strip(),
            **db_options,
        )

    # 4. Fetch Spot and ETF
    with conn:

        conn.execute("SET TIME ZONE 'UTC'")

        with track_pipeline_run(
            conn,
            dag_id="commodity_elt_pipeline",
        ) as run:

            batch_count = 0

            for feed_type in ("spot", "etf"):

                for symbol in ASSETS:

                    if batch_count:
                        time.sleep(1.1)

                    batch_count += 1

                    common = {
                        "conn": conn,
                        "symbol": symbol,
                        "tiingo_api_key": tiingo_key,
                        "tiingo_daily_cap": tiingo_cap,
                        "start": start,
                        "end": end,
                    }

                    if feed_type == "spot":

                        records = fetch_spot_series(
                            **common,
                            sifting_api_key=sifting_key,
                            sifting_daily_cap=sifting_cap,
                        )

                    else:

                        records = fetch_etf_series(
                            **common,
                            alpaca_api_key=alpaca_key,
                            alpaca_secret_key=alpaca_secret,
                            alpaca_daily_cap=alpaca_cap,
                        )

                    # Empty responses may occur on weekends
                    if not records:

                        logger.warning(
                            "No data: %s | %s",
                            feed_type,
                            symbol,
                        )

                        continue

                    # Validate contract boundaries
                    for record in records:

                        if (
                            record["symbol"] != symbol
                            or record["feed_type"] != feed_type
                            or record["interval"] != "1h"
                            or not (
                                start_dt
                                <= record["ts_utc"]
                                < end_dt
                            )
                        ):
                            raise ValueError(
                                "Unexpected record contract"
                            )

                    # 5. Store data in RAW
                    inserted = upsert_raw_prices(
                        conn,
                        records,
                    )

                    run.rows_loaded += inserted

                    logger.info(
                        "%s | %s | Fetched=%d | Inserted=%d",
                        feed_type,
                        symbol,
                        len(records),
                        inserted,
                    )

            logger.info(
                "Extract completed. Total inserted=%d",
                run.rows_loaded,
            )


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
