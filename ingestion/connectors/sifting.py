
"""Primary Spot Commodity connector using Sifting.io API."""

from __future__ import annotations

import logging
import math
from datetime import datetime, timezone, timedelta
from typing import Callable

import httpx

from ingestion.config import ASSETS, RawPriceRecord
from ingestion.connectors.fallback_provider import parse_utc

logger = logging.getLogger(__name__)


def fetch_sifting_series(
    symbol: str,
    api_key: str,
    start: str = "2026-08-01",
    end: str | None = None,
    interval: str = "1h",
    limit: int = 2000,
    *,
    before_request: Callable[[], bool] | None = None,
) -> list[RawPriceRecord]:

    # 1. Validate input
    if symbol not in ASSETS:
        raise ValueError(
            f"Unsupported symbol: {symbol}"
        )

    if not api_key.strip():
        raise ValueError("Missing Sifting API key")

    if interval != "1h":
        raise ValueError(
            f"Unsupported interval: {interval}"
        )

    if not 1 <= limit <= 2000:
        raise ValueError("Invalid page limit")

    start_dt = parse_utc(start)

    end_dt = (
        parse_utc(end)
        if end is not None
        else datetime.now(timezone.utc).replace(
            minute=0,
            second=0,
            microsecond=0,
        )
    )

    if start_dt >= end_dt:
        raise ValueError("Invalid date range")

    # 2. Resolve Spot ticker
    ticker = ASSETS[symbol]["sifting"]

    url = (
        f"https://api.sifting.io"
        f"/v1/hist/commodities/{ticker}/bars"
    )

    headers = {
        "X-API-Key": api_key,
        "Accept-Encoding": "gzip",
        "Accept": "application/json",
    }

    params = {
        "start": start_dt.date().isoformat(),
        "end": (
            end_dt - timedelta(seconds=1)
        ).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "interval": interval,
        "order": "asc",
        "limit": min(limit, 1000),
    }

    records: list[RawPriceRecord] = []
    skipped_inconsistent = 0

    seen_timestamps = set()
    seen_cursors = set()

    # 3. Fetch all pages
    while True:

        # Reserve quota before each HTTP request
        if before_request is not None:
            if not before_request():
                raise RuntimeError(
                    "Sifting quota exceeded"
                )

        response = httpx.get(
            url,
            headers=headers,
            params=params,
            timeout=20.0,
        )

        response.raise_for_status()

        payload = response.json()

        if not isinstance(payload, dict):
            raise ValueError(
                "Invalid Sifting response"
            )

        bars = payload.get("data")
        meta = payload.get("meta")

        if not isinstance(bars, list):
            raise ValueError("Invalid Sifting data")

        if not isinstance(meta, dict):
            raise ValueError("Invalid Sifting metadata")

        if meta.get("symbol") != ticker:
            raise ValueError("Unexpected Sifting ticker")

        if meta.get("interval") != interval:
            raise ValueError("Unexpected Sifting interval")

        # 4. Normalize and validate bars
        for bar in bars:

            timestamp = bar["t"]

            if type(timestamp) is not int:
                raise ValueError("Invalid Unix timestamp")

            ts_utc = datetime.fromtimestamp(
                timestamp / 1000,
                tz=timezone.utc,
            )

            if not start_dt <= ts_utc < end_dt:
                continue

            if timestamp % 3600000 != 0:
                raise ValueError("Invalid hourly timestamp")

            o = float(bar["o"])
            h = float(bar["h"])
            l = float(bar["l"])
            c = float(bar["c"])

            if not all(
                math.isfinite(x) and x > 0
                for x in (o, h, l, c)
            ):
                raise ValueError("Invalid OHLC values")

            if not l <= min(o, c) <= max(o, c) <= h:
                skipped_inconsistent += 1
                logger.warning(
                    "Skipping inconsistent Sifting OHLC bar for %s at %s: o=%s h=%s l=%s c=%s",
                    symbol,
                    ts_utc.isoformat(),
                    o,
                    h,
                    l,
                    c,
                )
                continue

            volume = (
                float(bar["v"])
                if bar.get("v") is not None
                else None
            )

            if volume is not None:
                if not math.isfinite(volume) or volume < 0:
                    raise ValueError("Invalid volume")

            if ts_utc in seen_timestamps:
                raise ValueError(
                    "Duplicate Sifting timestamp"
                )

            seen_timestamps.add(ts_utc)

            record: RawPriceRecord = {
                "symbol": symbol,
                "feed_type": "spot",
                "source": "sifting",
                "interval": interval,
                "ts_utc": ts_utc,
                "open": o,
                "high": h,
                "low": l,
                "close": c,
                "volume": volume,
                "raw_payload": bar,
            }

            records.append(record)

        # 5. Handle cursor pagination
        next_cursor = meta.get("next_cursor")

        if not next_cursor:
            break

        if not isinstance(next_cursor, str):
            raise ValueError("Invalid pagination cursor")

        if next_cursor in seen_cursors:
            raise RuntimeError(
                "Repeated Sifting pagination cursor"
            )

        seen_cursors.add(next_cursor)

        params["cursor"] = next_cursor

    if skipped_inconsistent > 0 and not records:
        raise ValueError(
            f"All {skipped_inconsistent} Sifting OHLC bars for {symbol} were invalid/inconsistent"
        )

    return sorted(
        records,
        key=lambda record: record["ts_utc"],
    )
