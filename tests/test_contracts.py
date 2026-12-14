"""Frozen contract & skeleton smoke tests (run on every PR via GitHub Actions)."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import app
from api.schemas import MonthlySummaryItem
from ingestion.config import ASSETS, FEEDS

ROOT = Path(__file__).resolve().parent.parent

SEED_AGG_ROW_RE = re.compile(
    r"\('([A-Z]+)',\s*'(spot|etf)',\s*'(?:12h|daily|weekly|monthly)',\s*'[^']+',\s*"
    r"([0-9.]+),\s*([0-9.]+),\s*([0-9.]+),\s*([0-9.]+),",
)


def test_required_sql_contract_files_exist() -> None:
    schema_sql = (ROOT / "sql" / "00_schema.sql").read_text(encoding="utf-8")
    seed_sql = (ROOT / "sql" / "01_seed_sample.sql").read_text(encoding="utf-8")

    for table in (
        "raw.commodity_prices_raw",
        "clean.commodity_prices_hourly",
        "mart.commodity_prices_agg",
        "mart.monthly_summary",
        "ops.api_quota_log",
        "ops.pipeline_runs",
    ):
        assert table in schema_sql, f"Missing table contract: {table}"

    assert "feed_type" in schema_sql, "Missing dual-feed partition column: feed_type"
    assert (
        "UNIQUE (symbol, feed_type, source, interval, ts_utc)" in schema_sql
    ), "Raw table UNIQUE constraint must include feed_type to avoid spot/etf collisions"
    assert "'spot'" in seed_sql and "'etf'" in seed_sql, "Seed SQL must include both spot and etf feeds"

    for sym in ("GOLD", "NATGAS", "OIL"):
        assert f"'{sym}'" in seed_sql, f"Missing Day-1 seed rows for {sym}"


def test_seed_agg_ohlc_bounds_valid() -> None:
    seed_sql = (ROOT / "sql" / "01_seed_sample.sql").read_text(encoding="utf-8")
    matches = SEED_AGG_ROW_RE.findall(seed_sql)
    assert matches, "Expected seeded rows in mart.commodity_prices_agg"

    for sym, feed, open_s, high_s, low_s, close_s in matches:
        o, h, l, c = float(open_s), float(high_s), float(low_s), float(close_s)
        assert 0 < l <= o <= h, f"Invalid open/high/low bounds for {(sym, feed)}: {o}, {h}, {l}"
        assert 0 < l <= c <= h, f"Invalid close/high/low bounds for {(sym, feed)}: {c}, {h}, {l}"


def test_canonical_assets_registry() -> None:
    assert set(FEEDS.keys()) == {"spot", "etf"}
    assert set(ASSETS.keys()) == {"GOLD", "NATGAS", "OIL"}
    for sym, meta in ASSETS.items():
        assert meta.get("sifting"), f"Missing sifting ticker for {sym}"
        assert meta.get("tiingo"), f"Missing tiingo ticker for {sym}"
        assert meta.get("alpaca"), f"Missing alpaca ticker for {sym}"
        assert meta.get("unit"), f"Missing spot unit for {sym}"
        assert meta.get("etf_unit") == "USD/share", f"Missing etf_unit USD/share for {sym}"


def test_monthly_summary_item_accepts_db_feed_type_column() -> None:
    item = MonthlySummaryItem.model_validate(
        {
            "symbol": "OIL",
            "feed_type": "etf",
            "year_month": "2026-01",
            "avg_close": 71.2,
            "min_low": 68.5,
            "max_high": 74.1,
            "data_points": 150,
        }
    )
    assert item.feed == "etf"


def test_api_health_and_assets_routes() -> None:
    client = TestClient(app)

    health_resp = client.get("/api/v1/health")
    assert health_resp.status_code == 200
    body = health_resp.json()
    assert body["status"] == "ok"
    assert body["llm_enabled"] is False

    assets_resp = client.get("/api/v1/assets")
    assert assets_resp.status_code == 200
    items = assets_resp.json()
    symbols = {item["symbol"] for item in items}
    assert symbols == {"GOLD", "NATGAS", "OIL"}
    for item in items:
        assert item["etf_ticker"] in {"GLD", "UNG", "USO"}
        assert item["etf_unit"] == "USD/share"
