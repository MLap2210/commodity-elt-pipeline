"""FROZEN API CONTRACT: Pydantic v2 response & request schemas shared by API and Dashboard."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import AliasChoices, BaseModel, Field

CanonicalSymbol = Literal["GOLD", "NATGAS", "OIL"]
FeedType = Literal["spot", "etf"]
Granularity = Literal["12h", "daily", "weekly", "monthly"]


class HealthResponse(BaseModel):
    status: str
    database_configured: bool
    llm_enabled: bool


class AssetInfo(BaseModel):
    symbol: CanonicalSymbol
    name: str
    unit: str
    etf_ticker: str
    etf_unit: str = "USD/share"


class PricePoint(BaseModel):
    bucket_start_utc: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    pct_change: float | None = None
    ma_7: float | None = None
    volatility: float | None = None


class PricesResponse(BaseModel):
    symbol: CanonicalSymbol
    feed: FeedType = "spot"
    unit: str = ""
    granularity: Granularity
    month: str | None = Field(default=None, description="Optional YYYY-MM filter")
    points: list[PricePoint]


class MonthlySummaryItem(BaseModel):
    symbol: CanonicalSymbol
    feed: FeedType = Field(default="spot", validation_alias=AliasChoices("feed", "feed_type"))
    year_month: str
    avg_close: float
    min_low: float
    max_high: float
    monthly_return_pct: float | None = None
    data_points: int


class MonthlySummaryResponse(BaseModel):
    symbol: CanonicalSymbol
    feed: FeedType = "spot"
    unit: str = ""
    months: list[MonthlySummaryItem]


class AnalysisResponse(BaseModel):
    symbol: CanonicalSymbol
    feed: FeedType = "spot"
    unit: str = ""
    granularity: Granularity
    month: str | None = None
    latest_close: float
    period_return_pct: float
    rolling_volatility: float | None = None
    ma_7_latest: float | None = None
    trend_signal: str
    summary_bullets: list[str]


class LLMAnalysisRequest(BaseModel):
    symbol: CanonicalSymbol
    feed: FeedType = "spot"
    granularity: Granularity = "daily"
    month: str | None = None


class LLMAnalysisResponse(BaseModel):
    enabled: bool
    symbol: CanonicalSymbol
    commentary: str
    model: str | None = None
