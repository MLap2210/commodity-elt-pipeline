"""Primary Spot Commodity connector using Sifting.io API (Member 1 ownership)."""

from __future__ import annotations

from ingestion.config import ASSETS, RawPriceRecord


def fetch_sifting_series(
    symbol: str,
    api_key: str,
    start: str = "2026-08-01",
    end: str | None = None,
    interval: str = "1h",
    limit: int = 2000,
) -> list[RawPriceRecord]:
    """Fetch 1h real spot commodity OHLCV bars from Sifting.io (5-month max window).

    TODO [Member 1]:
    1. Resolve provider ticker from `ASSETS[symbol]["sifting"]` (`XAUUSD`, `NATGAS`, `WTIUSD`).
    2. Call `GET https://api.sifting.io/v1/hist/commodities/{ticker}/bars` using `httpx.get(..., timeout=15.0)`
       with required headers `{"X-API-Key": api_key, "Accept-Encoding": "gzip"}`.
    3. Pass required query parameter `start` (`YYYY-MM-DD`, e.g. `"2026-08-01"` for 5m max window),
       optional `end`, `interval`, and `limit`.
    4. Handle cursor pagination via `meta.next_cursor` until all requested bars are retrieved.
    5. Convert each bar (`t` in Unix ms UTC, `o`, `h`, `l`, `c`, `v`) into a timezone-aware UTC `RawPriceRecord`
       with `feed_type="spot"` and `source="sifting"`.
    """
    if symbol not in ASSETS:
        raise ValueError(f"Unsupported canonical symbol: {symbol}")
    raise NotImplementedError("TODO [Member 1]: Implement fetch_sifting_series()")
