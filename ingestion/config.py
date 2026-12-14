"""FROZEN CONTRACT: Canonical asset registry, dual-feed metadata, and raw record schema."""

from __future__ import annotations

from datetime import datetime
from typing import Any, TypedDict

FEEDS: dict[str, dict[str, str]] = {
    "spot": {
        "label": "Spot Commodity (Sifting.io • 5m max)",
        "provider": "sifting",
        "history_window": "5m max (from 2026-07-26)",
    },
    "etf": {
        "label": "ETF Proxy (Alpaca • From Jan 1)",
        "provider": "alpaca",
        "unit": "USD/share",
        "history_window": "Full year (from 2026-01-01)",
    },
}

ASSETS: dict[str, dict[str, str]] = {
    "GOLD": {
        "name": "Gold Spot",
        "unit": "USD/oz",
        "etf_unit": "USD/share",
        "sifting": "XAUUSD",
        "tiingo": "xauusd",
        "alpaca": "GLD",
    },
    "NATGAS": {
        "name": "Natural Gas",
        "unit": "USD/MMBtu",
        "etf_unit": "USD/share",
        "sifting": "NATGAS",
        "tiingo": "UNG",
        "alpaca": "UNG",
    },
    "OIL": {
        "name": "Crude Oil WTI",
        "unit": "USD/bbl",
        "etf_unit": "USD/share",
        "sifting": "WTIUSD",
        "tiingo": "USO",
        "alpaca": "USO",
    },
}


class RawPriceRecord(TypedDict):
    """Exact dictionary shape produced by all ingestion connectors for loader.upsert_raw_prices."""

    symbol: str           # Canonical key: GOLD | NATGAS | OIL
    feed_type: str        # spot | etf
    source: str           # sifting | alpaca | tiingo
    interval: str         # 1h | 4h | 1day
    ts_utc: datetime      # Timezone-aware UTC datetime
    open: float
    high: float
    low: float
    close: float
    volume: float | None
    raw_payload: dict[str, Any]
