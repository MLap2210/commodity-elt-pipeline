"""Frozen contract & skeleton smoke tests (run on every PR via GitHub Actions)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from api.main import app
from ingestion.config import ASSETS, FEEDS

ROOT = Path(__file__).resolve().parent.parent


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
    assert "'spot'" in seed_sql and "'etf'" in seed_sql, "Seed SQL must include both spot and etf feeds"

    for sym in ("GOLD", "NATGAS", "OIL"):
        assert f"'{sym}'" in seed_sql, f"Missing Day-1 seed rows for {sym}"


def test_canonical_assets_registry() -> None:
    assert set(FEEDS.keys()) == {"spot", "etf"}
    assert set(ASSETS.keys()) == {"GOLD", "NATGAS", "OIL"}
    for sym, meta in ASSETS.items():
        assert meta.get("sifting"), f"Missing sifting ticker for {sym}"
        assert meta.get("tiingo"), f"Missing tiingo ticker for {sym}"
        assert meta.get("alpaca"), f"Missing alpaca ticker for {sym}"
        assert meta.get("unit"), f"Missing spot unit for {sym}"
        assert meta.get("etf_unit") == "USD/share", f"Missing etf_unit USD/share for {sym}"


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
