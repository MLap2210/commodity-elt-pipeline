"""Fallback market data connector (FMP / Tiingo) when primary hits quota or fails (Member 1)."""

from __future__ import annotations

from ingestion.config import ASSETS, RawPriceRecord


def fetch_fallback_series(
    symbol: str,
    fmp_api_key: str = "",
    tiingo_api_key: str = "",
    interval: str = "4h",
) -> list[RawPriceRecord]:
    """Fetch fallback commodity OHLCV candles from FMP or Tiingo.

    TODO [Member 1]:
    1. Prefer FMP historical chart endpoint (`ASSETS[symbol]["fmp"]`) if `fmp_api_key` is set.
    2. Fall back to Tiingo (`ASSETS[symbol]["tiingo"]`) if needed.
    3. Normalize payloads into `list[RawPriceRecord]` matching `ingestion/config.py`.
    """
    if symbol not in ASSETS:
        raise ValueError(f"Unsupported canonical symbol: {symbol}")
    raise NotImplementedError("TODO [Member 1]: Implement fetch_fallback_series()")
