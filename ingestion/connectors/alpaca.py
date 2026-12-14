"""ETF Proxy market data connector using Alpaca Markets API (Member 1 ownership)."""

from __future__ import annotations

from ingestion.config import ASSETS, RawPriceRecord


def fetch_alpaca_series(
    symbol: str,
    api_key: str,
    secret_key: str,
    start: str = "2026-01-01T00:00:00Z",
    end: str | None = None,
    timeframe: str = "1Hour",
    limit: int = 1000,
) -> list[RawPriceRecord]:
    """Fetch US ETF proxy 1h OHLCV bars (`GLD`, `UNG`, `USO`, USD/share) from Jan 1 onward.

    TODO [Member 1]:
    1. Resolve ETF ticker from `ASSETS[symbol]["alpaca"]` (`GLD`, `UNG`, `USO`).
    2. Call `GET https://data.alpaca.markets/v2/stocks/{ticker}/bars` with `httpx.get(..., timeout=15.0)`
       using headers `{"APCA-API-KEY-ID": api_key, "APCA-API-SECRET-KEY": secret_key}`.
    3. Pass `timeframe=timeframe`, `start=start` (`2026-01-01T00:00:00Z`), optional `end`, and `limit=limit`.
    4. Follow `next_page_token` until all pages are retrieved.
    5. Convert each bar (`t` RFC3339 UTC, `o`, `h`, `l`, `c`, `v`) into a timezone-aware UTC `RawPriceRecord`
       with `feed_type="etf"`, `source="alpaca"`, and `interval="1h"`.
    """
    if symbol not in ASSETS:
        raise ValueError(f"Unsupported canonical symbol: {symbol}")
    raise NotImplementedError("TODO [Member 1]: Implement fetch_alpaca_series()")
