"""FROZEN API CONTRACT: Pydantic v2 response & request schemas shared by API and Dashboard."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

CanonicalSymbol = Literal["GOLD", "NATGAS", "OIL"]
Granularity = Literal["12h", "daily", "weekly", "monthly"]


class HealthResponse(BaseModel):
    status: str
    database_configured: bool
    llm_enabled: bool


class AssetInfo(BaseModel):
    symbol: CanonicalSymbol
    name: str
    unit: str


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
    granularity: Granularity
    month: str | None = Field(default=None, description="Optional YYYY-MM filter")
    points: list[PricePoint]


class MonthlySummaryItem(BaseModel):
    symbol: CanonicalSymbol
    year_month: str
    avg_close: float
    min_low: float
    max_high: float
    monthly_return_pct: float | None = None
    data_points: int


class MonthlySummaryResponse(BaseModel):
    symbol: CanonicalSymbol
    months: list[MonthlySummaryItem]


class AnalysisResponse(BaseModel):
    symbol: CanonicalSymbol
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
    granularity: Granularity = "daily"
    month: str | None = None


class LLMAnalysisResponse(BaseModel):
    enabled: bool
    symbol: CanonicalSymbol
    commentary: str
    model: str | None = None
