
"""Market data orchestration for Member 1."""

from __future__ import annotations
from ingestion.connectors.sifting import fetch_sifting_series
import logging
from typing import Any

import httpx

from ingestion.config import ASSETS, RawPriceRecord

from ingestion.connectors.alpaca import (
    fetch_alpaca_series,
)

from ingestion.connectors.fallback_provider import (
    fetch_fallback_series,
    parse_utc,
)

from ingestion.loader import check_and_increment_quota


logger = logging.getLogger(__name__)


class QuotaExceededError(RuntimeError):
    pass


class DataUnavailableError(RuntimeError):
    pass


def reserve_quota(conn, provider, daily_cap):

    allowed = check_and_increment_quota(
        conn,
        provider=provider,
        daily_cap=daily_cap,
    )

    if not allowed:
        raise QuotaExceededError(
            f"{provider} quota exceeded"
        )

    return True


def fetch_etf_series(
    conn: Any,
    symbol: str,
    alpaca_api_key: str,
    alpaca_secret_key: str,
    tiingo_api_key: str = "",
    start: str = "",
    end: str = "",
    alpaca_daily_cap: int = 1000,
    tiingo_daily_cap: int = 450,
) -> list[RawPriceRecord]:

    # 1. Validate input
    if symbol not in ASSETS:
        raise ValueError(
            f"Unsupported symbol: {symbol}"
        )

    start_dt = parse_utc(start)
    end_dt = parse_utc(end)

    if start_dt >= end_dt:
        raise ValueError("Invalid date range")

    primary_failed = False

    # 2. Try primary provider
    try:

        logger.info(
            "Fetching %s ETF from Alpaca",
            symbol,
        )

        records = fetch_alpaca_series(
            symbol=symbol,
            api_key=alpaca_api_key,
            secret_key=alpaca_secret_key,
            start=start_dt.isoformat(),
            end=end_dt.isoformat(),
            timeframe="1Hour",
            before_request=lambda: reserve_quota(
                conn,
                "alpaca",
                alpaca_daily_cap,
            ),
        )

        records = [
            record for record in records
            if start_dt <= record["ts_utc"] < end_dt
        ]

        if records:

            logger.info(
                "Alpaca success: %s, %d records",
                symbol,
                len(records),
            )

            return records

        logger.warning(
            "Alpaca returned no data for %s",
            symbol,
        )

    except (
        QuotaExceededError,
        httpx.RequestError,
    ) as error:

        primary_failed = True

        logger.warning(
            "Alpaca failed for %s: %s",
            symbol,
            type(error).__name__,
        )

    except httpx.HTTPStatusError as error:

        status = error.response.status_code

        if status not in (
            401, 402, 403, 404, 429
        ) and not 500 <= status < 600:
            raise

        primary_failed = True

        logger.warning(
            "Alpaca HTTP %s for %s",
            status,
            symbol,
        )

    # 3. Try fallback provider
    tiingo_key = (tiingo_api_key or "").strip()

    if not tiingo_key:

        if primary_failed:

            logger.error(
                "ETF data unavailable for %s: Alpaca failed and TIINGO_API_KEY is not configured",
                symbol,
            )

            raise DataUnavailableError(
                f"ETF data unavailable for {symbol}"
            )

        logger.warning(
            "Tiingo fallback skipped for %s (TIINGO_API_KEY not configured)",
            symbol,
        )

        return []

    try:

        logger.info(
            "Switching %s ETF to Tiingo",
            symbol,
        )

        records = fetch_fallback_series(
            symbol=symbol,
            feed_type="etf",
            tiingo_api_key=tiingo_key,
            interval="1h",
            start=start_dt.isoformat(),
            end=end_dt.isoformat(),
            before_request=lambda: reserve_quota(
                conn,
                "tiingo",
                tiingo_daily_cap,
            ),
        )

        if not records and primary_failed:
            raise DataUnavailableError(
                f"No fallback data available for {symbol}"
            )

        logger.info(
            "Tiingo returned %d records for %s",
            len(records),
            symbol,
        )

        return records

    except (
        QuotaExceededError,
        httpx.HTTPError,
    ) as error:

        logger.error(
            "Tiingo failed for %s: %s",
            symbol,
            type(error).__name__,
        )

        raise DataUnavailableError(
            f"ETF data unavailable for {symbol}"
        ) from None

def fetch_spot_series(
    conn: Any,
    symbol: str,
    sifting_api_key: str,
    tiingo_api_key: str = "",
    start: str = "",
    end: str = "",
    sifting_daily_cap: int = 300,
    tiingo_daily_cap: int = 450,
) -> list[RawPriceRecord]:

    # 1. Validate input
    if symbol not in ASSETS:
        raise ValueError(
            f"Unsupported symbol: {symbol}"
        )

    start_dt = parse_utc(start)
    end_dt = parse_utc(end)

    if start_dt >= end_dt:
        raise ValueError("Invalid date range")

    primary_failed = False

    # 2. Try Sifting.io
    try:

        logger.info(
            "Fetching %s Spot from Sifting",
            symbol,
        )

        records = fetch_sifting_series(
            symbol=symbol,
            api_key=sifting_api_key,
            start=start_dt.isoformat(),
            end=end_dt.isoformat(),
            interval="1h",
            before_request=lambda: reserve_quota(
                conn,
                "sifting",
                sifting_daily_cap,
            ),
        )

        if records:

            logger.info(
                "Sifting success: %s, %d records",
                symbol,
                len(records),
            )

            return records

        logger.warning(
            "Sifting returned no data for %s",
            symbol,
        )

    except (
        QuotaExceededError,
        httpx.RequestError,
    ) as error:

        primary_failed = True

        logger.warning(
            "Sifting failed for %s: %s",
            symbol,
            type(error).__name__,
        )

    except httpx.HTTPStatusError as error:

        status = error.response.status_code

        if status not in (
            401, 402, 403, 404, 429
        ) and not 500 <= status < 600:

            raise

        primary_failed = True

        logger.warning(
            "Sifting HTTP %s for %s",
            status,
            symbol,
        )

    # 3. Prevent mixing Spot and ETF
    if symbol != "GOLD":

        if primary_failed:

            raise DataUnavailableError(
                f"Spot data unavailable for {symbol}. "
                "No compatible fallback provider."
            )

        # Empty response without provider failure
        return []

    # 4. GOLD Spot fallback using Tiingo
    tiingo_key = (tiingo_api_key or "").strip()

    if not tiingo_key:

        if primary_failed:

            logger.error(
                "GOLD Spot data unavailable: Sifting failed and TIINGO_API_KEY is not configured"
            )

            raise DataUnavailableError(
                "GOLD Spot data unavailable"
            )

        logger.warning(
            "Tiingo Spot fallback skipped for GOLD (TIINGO_API_KEY not configured)"
        )

        return []

    try:

        logger.info(
            "Switching GOLD Spot to Tiingo XAUUSD"
        )

        records = fetch_fallback_series(
            symbol="GOLD",
            feed_type="spot",
            tiingo_api_key=tiingo_key,
            interval="1h",
            start=start_dt.isoformat(),
            end=end_dt.isoformat(),
            before_request=lambda: reserve_quota(
                conn,
                "tiingo",
                tiingo_daily_cap,
            ),
        )

        if not records and primary_failed:

            raise DataUnavailableError(
                "GOLD Spot fallback returned no data"
            )

        logger.info(
            "Tiingo Spot returned %d records",
            len(records),
        )

        return records

    except (
        QuotaExceededError,
        httpx.HTTPError,
    ) as error:

        logger.error(
            "Tiingo Spot failed: %s",
            type(error).__name__,
        )

        raise DataUnavailableError(
            "GOLD Spot data unavailable"
        ) from None
