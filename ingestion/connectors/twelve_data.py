"""Primary market data connector using Twelve Data API (Member 1 ownership)."""

from __future__ import annotations

from ingestion.config import ASSETS, RawPriceRecord


def fetch_twelve_data_series(
    symbol: str,
    api_key: str,
    interval: str = "1h",
    outputsize: int = 120,
) -> list[RawPriceRecord]:
    """Fetch OHLCV candles from Twelve Data /time_series for GOLD, NATGAS, or OIL.

    TODO [Member 1]:
    1. Resolve provider ticker from `ASSETS[symbol]["twelve_data"]`.
    2. Call `GET https://api.twelvedata.com/time_series` using `httpx.get(..., timeout=15.0)`
       with params `symbol`, `interval`, `outputsize`, `timezone=UTC`, `apikey`.
    3. Handle API error JSON (`status == "error"`) or HTTP 429 cleanly.
    4. Parse each bar into a timezone-aware UTC `RawPriceRecord` list.
    """
    if symbol not in ASSETS:
        raise ValueError(f"Unsupported canonical symbol: {symbol}")
    raise NotImplementedError("TODO [Member 1]: Implement fetch_twelve_data_series()")
