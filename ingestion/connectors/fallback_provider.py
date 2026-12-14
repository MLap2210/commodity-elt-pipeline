
"""Fallback market data connector using Tiingo."""

from __future__ import annotations

import math
from datetime import datetime, timezone, timedelta
from typing import Callable

import httpx

from ingestion.config import ASSETS, RawPriceRecord


def fetch_fallback_series(
    symbol: str,
    feed_type: str = "spot",
    tiingo_api_key: str = "",
    interval: str = "1h",
    *,
    start: str = "2026-01-01",
    end: str | None = None,
    before_request: Callable[[], bool] | None = None,
) -> list[RawPriceRecord]:

    # 1. Validate input
    if symbol not in ASSETS:
        raise ValueError(f"Unsupported symbol: {symbol}")

    if feed_type not in ("spot", "etf"):
        raise ValueError(f"Unsupported feed_type: {feed_type}")

    if interval != "1h":
        raise ValueError(f"Unsupported interval: {interval}")

    # 2. Resolve endpoint
    if feed_type == "etf":

        ticker = ASSETS[symbol]["alpaca"]

        url = (
            f"https://api.tiingo.com"
            f"/iex/{ticker}/prices"
        )

    elif symbol == "GOLD":

        ticker = "xauusd"

        url = (
            f"https://api.tiingo.com"
            f"/tiingo/fx/{ticker}/prices"
        )

    else:
        raise ValueError(
            f"Tiingo spot fallback unavailable for {symbol}"
        )

    if not tiingo_api_key.strip():
        raise ValueError("Missing Tiingo API key")

    # 3. Prepare UTC date range
    start_dt = parse_utc(start)

    end_dt = (
        parse_utc(end)
        if end is not None
        else datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
    )

    if start_dt >= end_dt:
        raise ValueError("Invalid date range")

    headers = {
        "Authorization": f"Token {tiingo_api_key}",
        "Accept": "application/json",
    }

    params = {
        "startDate": start_dt.date().isoformat(),
        "endDate": (
            end_dt - timedelta(microseconds=1)
        ).date().isoformat(),
        "resampleFreq": "1hour",
    }

    if feed_type == "etf":
        params["columns"] = (
            "date,open,high,low,close,volume"
        )

    # 4. Reserve quota before HTTP request
    if before_request is not None:
        if not before_request():
            raise RuntimeError("Tiingo quota exceeded")

    # 5. Fetch data
    response = httpx.get(
        url,
        headers=headers,
        params=params,
        timeout=15.0,
    )

    response.raise_for_status()

    payload = response.json()

    if not isinstance(payload, list):
        raise ValueError("Invalid Tiingo response")

    records: list[RawPriceRecord] = []
    seen = set()

    # 6. Normalize data
    for bar in payload:

        if not isinstance(bar, dict):
            raise ValueError("Invalid Tiingo bar")

        returned_ticker = (
            bar.get("ticker")
            or bar.get("symbol")
            or ticker
        )

        if returned_ticker.upper() != ticker.upper():
            raise ValueError("Unexpected Tiingo ticker")

        ts_utc = parse_utc(bar["date"])

        if not start_dt <= ts_utc < end_dt:
            continue

        o = float(bar["open"])
        h = float(bar["high"])
        l = float(bar["low"])
        c = float(bar["close"])

        if not all(
            math.isfinite(x) and x > 0
            for x in (o, h, l, c)
        ):
            raise ValueError("Invalid OHLC values")

        if not l <= min(o, c) <= max(o, c) <= h:
            raise ValueError("Inconsistent OHLC values")

        volume = (
            float(bar["volume"])
            if bar.get("volume") is not None
            else None
        )

        if volume is not None:
            if not math.isfinite(volume) or volume < 0:
                raise ValueError("Invalid volume")

        if ts_utc in seen:
            raise ValueError("Duplicate Tiingo timestamp")

        seen.add(ts_utc)

        record: RawPriceRecord = {
            "symbol": symbol,
            "feed_type": feed_type,
            "source": "tiingo",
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

    return sorted(
        records,
        key=lambda record: record["ts_utc"],
    )


def parse_utc(value: str) -> datetime:

    dt = datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

    if dt.tzinfo is None:

        if len(value) != 10:
            raise ValueError("Timestamp must include timezone")

        dt = dt.replace(tzinfo=timezone.utc)

    return dt.astimezone(timezone.utc)
