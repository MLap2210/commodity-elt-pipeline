"""Fallback market data connector using Tiingo (Member 1 ownership)."""

from __future__ import annotations

from ingestion.config import ASSETS, RawPriceRecord


def fetch_fallback_series(
    symbol: str,
    feed_type: str = "spot",
    tiingo_api_key: str = "",
    interval: str = "1h",
) -> list[RawPriceRecord]:
    """Fetch fallback OHLCV bars from Tiingo without mixing spot and ETF units.

    TODO [Member 1]:
    1. If `feed_type == "spot"` and `symbol == "GOLD"`:
       call `GET https://api.tiingo.com/tiingo/fx/xauusd/prices?startDate=...&resampleFreq=1hour`
       with `feed_type="spot"` and `source="tiingo"` (never mix ETF prices into spot OIL/NATGAS!).
    2. If `feed_type == "etf"`:
       call `GET https://api.tiingo.com/iex/{ASSETS[symbol]["alpaca"]}/prices?startDate=...&resampleFreq=1hour`
       with `feed_type="etf"` and `source="tiingo"`.
    3. Normalize payloads into `list[RawPriceRecord]` matching `ingestion/config.py`.
    """
    if symbol not in ASSETS:
        raise ValueError(f"Unsupported canonical symbol: {symbol}")
    if feed_type not in ("spot", "etf"):
        raise ValueError(f"Unsupported feed_type: {feed_type}")
    raise NotImplementedError("TODO [Member 1]: Implement fetch_fallback_series()")
