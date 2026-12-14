"""FROZEN CONTRACT: Canonical asset registry and normalized raw record schema."""

from __future__ import annotations

from datetime import datetime
from typing import Any, TypedDict

ASSETS: dict[str, dict[str, str]] = {
    "GOLD": {
        "name": "Gold Spot",
        "unit": "USD/oz",
        "twelve_data": "XAU/USD",
        "fmp": "GCUSD",
        "tiingo": "xauusd",
    },
    "NATGAS": {
        "name": "Natural Gas",
        "unit": "USD/MMBtu",
        "twelve_data": "NG",
        "fmp": "NGUSD",
        "tiingo": "ng",
    },
    "OIL": {
        "name": "Crude Oil WTI",
        "unit": "USD/bbl",
        "twelve_data": "WTI/USD",
        "fmp": "CLUSD",
        "tiingo": "cl",
    },
}


class RawPriceRecord(TypedDict):
    """Exact dictionary shape produced by all ingestion connectors for loader.upsert_raw_prices."""

    symbol: str           # Canonical key: GOLD | NATGAS | OIL
    source: str           # twelve_data | fmp | tiingo
    interval: str         # 1h | 4h | 1day
    ts_utc: datetime      # Timezone-aware UTC datetime
    open: float
    high: float
    low: float
    close: float
    volume: float | None
    raw_payload: dict[str, Any]
