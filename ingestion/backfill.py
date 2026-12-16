
"""Historical commodity backfill for Member 1."""

from __future__ import annotations

import argparse
import logging
import os
import time

from datetime import date, datetime, timedelta, timezone

import psycopg
from dotenv import dotenv_values

from ingestion.config import ASSETS
from ingestion.fetcher import (
    fetch_etf_series,
    fetch_spot_series,
    DataUnavailableError,
)
from ingestion.loader import upsert_raw_prices
from ingestion.run_log import track_pipeline_run


logger = logging.getLogger(__name__)


def month_windows(start: date, end: date):

    if start >= end:
        raise ValueError("Invalid date range")

    current = start

    while current < end:

        next_month = (
            current.replace(day=28)
            + timedelta(days=4)
        ).replace(day=1)

        stop = min(next_month, end)

        yield current, stop

        current = stop


def run_backfill(
    conn,
    feed_type,
    start,
    end,
    settings,
    symbols=None,
    pause_seconds=1.1,
):

    if feed_type not in ("spot", "etf"):
        raise ValueError("Invalid feed type")

    if start >= end:
        raise ValueError("Invalid date range")

    if end > datetime.now(timezone.utc).date():
        raise ValueError("End must be a completed UTC date boundary")

    if pause_seconds < 0:
        raise ValueError("Invalid pause")

    symbols = tuple(
        dict.fromkeys(symbols or ASSETS)
    )

    for symbol in symbols:

        if symbol not in ASSETS:
            raise ValueError(
                f"Unsupported symbol: {symbol}"
            )

    tiingo_key = (
        settings.get("TIINGO_API_KEY") or ""
    ).strip()

    tiingo_cap = int(
        settings.get("TIINGO_DAILY_CAP") or "450"
    )

    if feed_type == "etf":

        alpaca_key = (
            settings.get("ALPACA_API_KEY") or ""
        ).strip()

        alpaca_secret = (
            settings.get("ALPACA_SECRET_KEY") or ""
        ).strip()

        alpaca_cap = int(
            settings.get("ALPACA_DAILY_CAP") or "1000"
        )

        if not alpaca_key or not alpaca_secret:
            raise ValueError("Missing Alpaca credentials")

    else:

        sifting_key = (
            settings.get("SIFTING_API_KEY") or ""
        ).strip()

        sifting_cap = min(
            300,
            int(
                settings.get("SIFTING_DAILY_CAP")
                or "300"
            ),
        )

        if not sifting_key:
            raise ValueError("Missing Sifting API key")

    batch_count = 0

    with track_pipeline_run(
        conn,
        dag_id=f"m1_backfill_{feed_type}",
    ) as run:

        for window_start, window_end in month_windows(
            start, end
        ):

            for symbol in symbols:

                if batch_count:
                    time.sleep(pause_seconds)

                batch_count += 1

                logger.info(
                    "Fetching %s | %s | %s -> %s",
                    feed_type,
                    symbol,
                    window_start,
                    window_end,
                )

                common = {
                    "conn": conn,
                    "symbol": symbol,
                    "tiingo_api_key": tiingo_key,
                    "tiingo_daily_cap": tiingo_cap,
                    "start": window_start.isoformat(),
                    "end": window_end.isoformat(),
                }

                # Fetch selected data feed
                if feed_type == "etf":

                    records = fetch_etf_series(
                        **common,
                        alpaca_api_key=alpaca_key,
                        alpaca_secret_key=alpaca_secret,
                        alpaca_daily_cap=alpaca_cap,
                    )

                else:

                    records = fetch_spot_series(
                        **common,
                        sifting_api_key=sifting_key,
                        sifting_daily_cap=sifting_cap,
                    )

                # Empty historical windows require review
                if not records:

                    raise DataUnavailableError(
                        f"Empty backfill: "
                        f"{feed_type} {symbol} "
                        f"{window_start} -> {window_end}"
                    )

                # Protect feed boundaries
                for record in records:

                    if (
                        record["symbol"] != symbol
                        or record["feed_type"] != feed_type
                        or record["interval"] != "1h"
                    ):
                        raise ValueError(
                            "Unexpected record contract"
                        )

                # Save RAW and count committed rows
                inserted = upsert_raw_prices(
                    conn,
                    records,
                )

                run.rows_loaded += inserted

                logger.info(
                    "Fetched=%d | Inserted=%d | "
                    "Ignored=%d | Total inserted=%d",
                    len(records),
                    inserted,
                    len(records) - inserted,
                    run.rows_loaded,
                )

        total_inserted = run.rows_loaded

    return total_inserted


def connect_database(settings=None):

    settings = settings or {}

    use_local_db = (
        os.getenv("M1_LOCAL_DB")
        or settings.get("M1_LOCAL_DB")
        or ""
    ).strip() == "1"

    database_url = (
        os.getenv("DATABASE_URL")
        or settings.get("DATABASE_URL")
        or ""
    ).strip()

    if database_url and not use_local_db:
        conn = psycopg.connect(
            database_url,
            autocommit=True,
            connect_timeout=10,
        )
    else:
        conn = psycopg.connect(
            host=(
                os.getenv("POSTGRES_HOST")
                or settings.get("POSTGRES_HOST")
                or "127.0.0.1"
            ),
            port=int(
                os.getenv("POSTGRES_PORT")
                or settings.get("POSTGRES_PORT")
                or "5433"
            ),
            dbname=(
                os.getenv("POSTGRES_DB")
                or settings.get("POSTGRES_DB")
                or "commodity_elt"
            ),
            user=(
                os.getenv("POSTGRES_USER")
                or settings.get("POSTGRES_USER")
                or "commodity"
            ),
            password=(
                os.getenv("POSTGRES_PASSWORD")
                or settings.get("POSTGRES_PASSWORD")
                or ""
            ),
            autocommit=True,
            connect_timeout=5,
        )

    try:
        conn.execute("SET TIME ZONE 'UTC'")
    except Exception:
        conn.close()
        raise
    return conn


connect_local = connect_database


def main():

    parser = argparse.ArgumentParser(
        description="Member 1 historical backfill"
    )

    parser.add_argument(
        "--feed",
        required=True,
        choices=["spot", "etf"],
    )

    parser.add_argument(
        "--start",
        required=True,
        type=date.fromisoformat,
    )

    parser.add_argument(
        "--end",
        required=True,
        type=date.fromisoformat,
    )

    parser.add_argument(
        "--symbol",
        action="append",
        choices=list(ASSETS),
    )

    parser.add_argument(
        "--execute",
        action="store_true",
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    symbols = args.symbol or list(ASSETS)

    if not args.execute:

        print("DRY RUN - No API or database writes")

        for start, end in month_windows(
            args.start, args.end
        ):
            for symbol in symbols:
                print(
                    args.feed,
                    symbol,
                    start,
                    "->",
                    end,
                )

        return

    settings = dotenv_values(
        ".env",
        encoding="utf-8-sig",
    )

    with connect_local(settings) as conn:

        inserted = run_backfill(
            conn=conn,
            feed_type=args.feed,
            start=args.start,
            end=args.end,
            settings=settings,
            symbols=symbols,
        )

    print("\n===== BACKFILL COMPLETED =====")
    print("Feed:", args.feed)
    print("Total inserted:", inserted)


if __name__ == "__main__":
    main()
