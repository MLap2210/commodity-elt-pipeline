"""Quantitative metrics & market insight calculation engine (Member 3 ownership)."""

from __future__ import annotations

from typing import Any

from api.schemas import AnalysisResponse, CanonicalSymbol, FeedType, Granularity


def compute_asset_analysis(
    symbol: CanonicalSymbol,
    granularity: Granularity,
    rows: list[dict[str, Any]],
    month: str | None = None,
    feed: FeedType = "spot",
) -> AnalysisResponse:
    """Compute quantitative metrics & text bullets from mart rows.

    TODO [Member 3]:
    1. Extract series close prices and compute `period_return_pct` from first to last bucket.
    2. Determine `trend_signal` (e.g. `'Bullish'` if latest close > latest `ma_7`, `'Bearish'`, or `'Neutral'`).
    3. Extract `rolling_volatility` and summarize key min/max/trend highlights into `summary_bullets`.
    4. Set `feed=feed` and `unit` from `ASSETS[symbol]` (`unit` for `spot`, `etf_unit` for `etf`),
       and return an `AnalysisResponse` instance matching `api/schemas.py`.
    """
    raise NotImplementedError("TODO [Member 3]: Implement compute_asset_analysis()")
