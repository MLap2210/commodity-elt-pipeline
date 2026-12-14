"""ETF Proxy market data connector using Alpaca Markets API."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable

import httpx

from ingestion.config import ASSETS, RawPriceRecord


def fetch_alpaca_series(
    symbol: str,
    api_key: str,
    secret_key: str,
    start: str = "2026-01-01T00:00:00Z",
    end: str | None = None,
    timeframe: str = "1Hour",
    limit: int = 1000,
    *,
    feed: str = "iex",
    before_request: Callable[[], bool] | None = None,
) -> list[RawPriceRecord]:

    # 1. Validate input
    if symbol not in ASSETS:
        raise ValueError(
            f"Unsupported canonical symbol: {symbol}"
        )

    interval_map = {
        "1Hour": "1h",
        "4Hour": "4h",
        "1Day": "1day",
    }

    if timeframe not in interval_map:
        raise ValueError(
            f"Unsupported timeframe: {timeframe}"
        )

    if not api_key or not secret_key:
        raise ValueError("Missing Alpaca credentials")

    if not 1 <= limit <= 10000:
        raise ValueError("Invalid page limit")

    # 2. Resolve ETF ticker
    ticker = ASSETS[symbol]["alpaca"]

    url = (
        f"https://data.alpaca.markets"
        f"/v2/stocks/{ticker}/bars"
    )

    headers = {
        "APCA-API-KEY-ID": api_key,
        "APCA-API-SECRET-KEY": secret_key,
        "Accept": "application/json",
    }

    params = {
        "timeframe": timeframe,
        "start": start,
        "limit": limit,
        "feed": feed,
        "adjustment": "raw",
        "sort": "asc",
    }

    if end is not None:
        params["end"] = end

    records: list[RawPriceRecord] = []
    seen_tokens: set[str] = set()

    # 3. Fetch all pages
    while True:

        # Quota check before each HTTP request
        if before_request is not None:
            if not before_request():
                raise RuntimeError(
                    "Alpaca quota exceeded"
                )

        response = httpx.get(
            url,
            headers=headers,
            params=params,
            timeout=15.0,
        )

        response.raise_for_status()

        payload = response.json()

        if "bars" not in payload:
            raise ValueError(
                "Invalid Alpaca response"
            )

        bars = payload["bars"] or []

        # 4. Normalize each bar
        for bar in bars:

            ts_utc = datetime.fromisoformat(
                bar["t"].replace("Z", "+00:00")
            ).astimezone(timezone.utc)

            record: RawPriceRecord = {
                "symbol": symbol,
                "feed_type": "etf",
                "source": "alpaca",
                "interval": interval_map[timeframe],
                "ts_utc": ts_utc,
                "open": float(bar["o"]),
                "high": float(bar["h"]),
                "low": float(bar["l"]),
                "close": float(bar["c"]),
                "volume": (
                    float(bar["v"])
                    if bar.get("v") is not None
                    else None
                ),
                "raw_payload": bar,
            }

            records.append(record)

        # 5. Handle pagination
        next_token = payload.get("next_page_token")

        if not next_token:
            break

        if next_token in seen_tokens:
            raise RuntimeError(
                "Repeated Alpaca pagination token"
            )

        seen_tokens.add(next_token)
        params["page_token"] = next_token

    # 6. Return normalized records
    return records