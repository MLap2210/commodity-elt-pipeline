
"""Quantitative metrics & market insight calculation engine (Member 3 ownership)."""

from __future__ import annotations

from typing import Any

from api.schemas import (
    AnalysisResponse,
    CanonicalSymbol,
    FeedType,
    Granularity,
)
from ingestion.config import ASSETS


def compute_asset_analysis(
    symbol: CanonicalSymbol,
    granularity: Granularity,
    rows: list[dict[str, Any]],
    month: str | None = None,
    feed: FeedType = "spot",
) -> AnalysisResponse:

    # 1. Validate input data
    if not rows:
        raise ValueError("No price data available for the selected period")

    # 2. Resolve unit based on feed
    unit = (
        ASSETS[symbol]["unit"]
        if feed == "spot"
        else ASSETS[symbol]["etf_unit"]
    )

    # 3. Extract closing prices
    close_prices = [float(row["close"]) for row in rows]

    first_close = close_prices[0]
    latest_close = close_prices[-1]

    # 4. Calculate period return
    if first_close == 0:
        raise ValueError("Initial closing price cannot be zero")

    period_return_pct = (
        (latest_close - first_close) / first_close
    ) * 100

    # 5. Extract latest indicators
    latest_row = rows[-1]

    ma_7_latest = latest_row.get("ma_7")
    rolling_volatility = latest_row.get("volatility")

    if ma_7_latest is not None:
        ma_7_latest = float(ma_7_latest)

    if rolling_volatility is not None:
        rolling_volatility = float(rolling_volatility)

    # 6. Determine trend signal
    if ma_7_latest is None:
        trend_signal = "Neutral"
    elif latest_close > ma_7_latest:
        trend_signal = "Bullish"
    elif latest_close < ma_7_latest:
        trend_signal = "Bearish"
    else:
        trend_signal = "Neutral"

    # 7. Calculate highest and lowest prices
    highest_price = max(float(row["high"]) for row in rows)
    lowest_price = min(float(row["low"]) for row in rows)

    # 8. Generate quantitative insights
    summary_bullets = [
        f"Asset: {symbol} ({feed.upper()} feed).",
        f"Latest closing price: {latest_close:.2f} {unit}.",
        f"Period return: {period_return_pct:+.2f}%.",
        f"Highest price: {highest_price:.2f} {unit}.",
        f"Lowest price: {lowest_price:.2f} {unit}.",
        f"Trend signal: {trend_signal}.",
    ]

    if len(rows) == 1:
        summary_bullets.append(
            "Only one price point is available; "
            "period return does not measure a change over time."
        )

    if ma_7_latest is not None:
        summary_bullets.append(
            f"Latest MA7: {ma_7_latest:.2f} {unit}."
        )
    else:
        summary_bullets.append(
            "MA7 is unavailable; trend cannot be assessed."
        )

    if rolling_volatility is not None:
        summary_bullets.append(
            f"Latest rolling volatility: {rolling_volatility:.2f}."
        )

    # 9. Return response matching the API contract
    return AnalysisResponse(
        symbol=symbol,
        feed=feed,
        unit=unit,
        granularity=granularity,
        month=month,
        latest_close=latest_close,
        period_return_pct=round(period_return_pct, 2),
        rolling_volatility=rolling_volatility,
        ma_7_latest=ma_7_latest,
        trend_signal=trend_signal,
        summary_bullets=summary_bullets,
    )
