"""Commodity dashboard: demo data or the shared FastAPI contract."""
from __future__ import annotations

import math
import os
from datetime import datetime, timedelta, timezone

import httpx
import plotly.graph_objects as go
import streamlit as st

API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000").rstrip("/")
ASSET_LABELS = {"Gold (XAU/USD)": "GOLD", "NatGas (NG)": "NATGAS", "Oil (WTI)": "OIL"}
TIMEFRAME_LABELS = {"12 hr": "12h", "Daily": "daily", "Weekly": "weekly", "Monthly": "monthly"}
FEED_MODES = {"Spot Commodity (Sifting.io primary)": "spot", "ETF Proxy (Alpaca primary)": "etf"}
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTH_OPTIONS = {
    feed: {"All Months": None, **{f"{MONTH_NAMES[i - 1]} 2026": f"2026-{i:02d}" for i in months}}
    for feed, months in {"spot": range(7, 13), "etf": range(1, 13)}.items()
}
SPOT_UNITS = {"GOLD": "USD/oz", "NATGAS": "USD/MMBtu", "OIL": "USD/bbl"}
ETF_TICKERS = {"GOLD": "GLD", "NATGAS": "UNG", "OIL": "USO"}


def api_request(path: str, params: dict | None = None, payload: dict | None = None) -> dict:
    """Call the backend and surface transport, HTTP, and malformed-response errors."""
    try:
        with httpx.Client(timeout=60.0) as client:
            response = client.post(f"{API_BASE_URL}{path}", json=payload) if payload is not None else client.get(f"{API_BASE_URL}{path}", params=params)
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict):
                raise ValueError("Response is not a JSON object")
            return result
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404 and path == "/api/v1/analysis":
            return {}
        raise RuntimeError(f"API {path} trả lỗi HTTP {exc.response.status_code}.") from exc
    except httpx.RequestError as exc:
        raise RuntimeError(f"Không thể kết nối API {path}: {exc}") from exc
    except ValueError as exc:
        raise RuntimeError(f"API {path} trả dữ liệu không hợp lệ: {exc}") from exc


def demo_data(symbol: str, granularity: str, month: str | None, feed: str = "spot") -> list[dict]:
    """Generate deterministic, explicitly fictional OHLC candles for UI development."""
    # Independent fictional patterns make asset changes visible in both prices and returns.
    base, drift, amplitude, phase = {
        "GOLD": (2200.0, 0.0010, 0.025, 0.0),
        "NATGAS": (2.8, -0.0004, 0.075, 1.4),
        "OIL": (75.0, 0.0003, 0.045, 2.7),
    }[symbol]
    if feed == "etf":
        base = {"GOLD": 205.0, "NATGAS": 17.0, "OIL": 67.0}[symbol]
        phase += 0.7
    start = datetime(2026, 7 if feed == "spot" else 1, 1, tzinfo=timezone.utc)
    end = datetime(2027, 1, 1, tzinfo=timezone.utc)
    step = {"12h": timedelta(hours=12), "daily": timedelta(days=1), "weekly": timedelta(days=7), "monthly": None}[granularity]
    all_points = []
    current = start
    i = 0
    while current < end:
        opening = base * (1 + i * drift + amplitude * math.sin(i / 4 + phase))
        closing = opening * (1 + amplitude * 0.48 * math.sin(i * 1.7 + phase))
        all_points.append({"bucket_start_utc": current.isoformat(), "open": opening, "high": max(opening, closing) * 1.008, "low": min(opening, closing) * 0.992, "close": closing, "volume": 0, "ma_7": None})
        recent = all_points[-7:]
        all_points[-1]["ma_7"] = sum(p["close"] for p in recent) / len(recent)
        i += 1
        if step is None:
            current = datetime(current.year + (current.month == 12), current.month % 12 + 1, 1, tzinfo=timezone.utc)
        else:
            current += step
    return [p for p in all_points if month is None or p["bucket_start_utc"].startswith(month)]


def format_number(value, suffix: str = "") -> str:
    return f"{value:,.2f}{suffix}" if isinstance(value, (int, float)) else "N/A"


st.set_page_config(page_title="Commodity ELT Dashboard", layout="wide")
st.title("Gold / NatGas / Oil — ELT Market Dashboard")
selected_asset = st.radio("Select Commodity", list(ASSET_LABELS), horizontal=True)
symbol = ASSET_LABELS[selected_asset]
left, right = st.columns([1, 3], gap="large")
with left:
    st.subheader("Filters")
    feed = FEED_MODES[st.radio("Graph Feed Mode", list(FEED_MODES))]
    timeframe_label = st.radio("Timeframe", list(TIMEFRAME_LABELS), index=1)
    granularity = TIMEFRAME_LABELS[timeframe_label]
    mode = st.radio("Data source", ["API", "Demo"], help="API reads from the configured backend. Demo uses fictional values.")
    monthly = []
    if mode == "API":
        st.caption(f"API: {API_BASE_URL}")
        if st.button("Refresh data"):
            st.rerun()
        try:
            monthly = api_request("/api/v1/monthly-summary", {"symbol": symbol, "feed": feed}).get("months", [])
        except RuntimeError as exc:
            st.warning(str(exc))
        available_months = sorted({row["year_month"] for row in monthly if row.get("year_month")})
        month_map = {"All Months": None, **{m: m for m in available_months}}
    else:
        month_map = MONTH_OPTIONS[feed]
    month = month_map[st.selectbox("Month Slice (UTC)", list(month_map), key=f"month_{mode}_{symbol}_{feed}")]
    st.caption("Nguồn hiển thị là nguồn chính; pipeline có thể dùng Tiingo dự phòng.")
    if granularity == "weekly" and month:
        st.caption("Tuần được lọc theo tháng chứa thời điểm bắt đầu tuần (UTC).")

unit = "USD/share" if feed == "etf" else SPOT_UNITS[symbol]
feed_label = f"ETF • {ETF_TICKERS[symbol]}" if feed == "etf" else "SPOT"

with right:
    if mode == "Demo":
        st.warning("DEMO — Dữ liệu giả lập, không phải giá thị trường. Các chỉ số chỉ dùng để kiểm tra giao diện.")
        points = demo_data(symbol, granularity, month, feed)
        analysis = None
        monthly = []
        for m in list(MONTH_OPTIONS[feed].values())[1:]:
            rows = demo_data(symbol, "daily", m, feed)
            closes = [p["close"] for p in rows]
            monthly.append({"year_month": m, "avg_close": sum(closes) / len(closes), "min_low": min(p["low"] for p in rows), "max_high": max(p["high"] for p in rows), "monthly_return_pct": (closes[-1] / rows[0]["open"] - 1) * 100, "data_points": len(rows)})
        if points:
            closes = [p["close"] for p in points]
            analysis = {"latest_close": closes[-1], "period_return_pct": (closes[-1] / closes[0] - 1) * 100, "rolling_volatility": None, "trend_signal": "N/A", "summary_bullets": ["Chỉ số được tính từ dữ liệu giả lập."]}
        health = {}
    else:
        points, analysis, health = [], None, {}
        params = {"symbol": symbol, "feed": feed, "granularity": granularity}
        if month:
            params["month"] = month
        try:
            prices_response = api_request("/api/v1/prices", params)
            points = prices_response.get("points", [])
            unit = prices_response.get("unit") or unit
        except RuntimeError as exc:
            st.error(str(exc))
        try:
            analysis = api_request("/api/v1/analysis", params)
        except RuntimeError as exc:
            st.warning(str(exc))
        try:
            health = api_request("/api/v1/health")
        except RuntimeError:
            pass
        if health and not health.get("database_configured"):
            st.warning("API chưa cấu hình DATABASE_URL. Trạng thái cấu hình không xác nhận kết nối cơ sở dữ liệu.")

    st.subheader(f"Graph — {selected_asset} [{feed_label}] ({timeframe_label})")
    if points:
        fig = go.Figure(go.Candlestick(x=[p["bucket_start_utc"] for p in points], open=[p["open"] for p in points], high=[p["high"] for p in points], low=[p["low"] for p in points], close=[p["close"] for p in points], name="OHLC"))
        if any(p.get("ma_7") is not None for p in points):
            fig.add_trace(go.Scatter(x=[p["bucket_start_utc"] for p in points], y=[p.get("ma_7") for p in points], mode="lines", name="MA 7"))
        fig.update_layout(template="plotly_white", height=400, xaxis_title="Time (UTC)", yaxis_title=f"Price ({unit})", xaxis_rangeslider_visible=False)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Không có dữ liệu giá cho bộ lọc hiện tại.")

    st.caption("MA7: trung bình tối đa 7 kỳ gần nhất, có thể gồm ít hơn 7 kỳ khi dữ liệu mới bắt đầu.")
    st.subheader("Analysis")
    st.caption("Volatility: độ lệch chuẩn mẫu của phần trăm thay đổi trong tối đa 7 kỳ gần nhất; không quy đổi theo năm.")
    if analysis:
        cols = st.columns(4)
        cols[0].metric(f"Latest Close ({analysis.get('unit') or unit})", format_number(analysis.get("latest_close")))
        cols[1].metric("Period Return", format_number(analysis.get("period_return_pct"), "%"))
        cols[2].metric("Volatility", format_number(analysis.get("rolling_volatility")))
        cols[3].metric("Trend", analysis.get("trend_signal") or "N/A")
        for bullet in analysis.get("summary_bullets", []):
            st.write(f"• {bullet}")
    else:
        st.info("Chưa có dữ liệu phân tích cho bộ lọc hiện tại.")

    st.subheader(f"Monthly summary ({unit})")
    st.caption("Monthly return: thay đổi từ giá mở đầu tháng đến giá đóng cuối tháng. Dữ liệu demo dùng các nến ngày giả lập.")
    if monthly:
        st.dataframe(monthly, use_container_width=True, hide_index=True)
    else:
        st.info("Chưa có dữ liệu tổng hợp theo tháng.")

    if mode == "API" and health.get("llm_enabled"):
        if st.button("Generate Optional LLM Commentary"):
            try:
                result = api_request("/api/v1/analysis/llm", payload={"symbol": symbol, "feed": feed, "granularity": granularity, "month": month})
                if result.get("enabled"):
                    st.success(result.get("commentary", ""))
                else:
                    st.info(result.get("commentary", "LLM chưa được bật."))
            except RuntimeError as exc:
                st.warning(str(exc))
