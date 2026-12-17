"""Commodity dashboard backed by the shared FastAPI contract."""
from __future__ import annotations

import csv
import io
import os

import httpx
import plotly.graph_objects as go
import streamlit as st

API_BASE_URL = os.environ.get("API_BASE_URL", "https://commodity-elt-pipeline.onrender.com").rstrip("/")
ASSET_LABELS = {"Gold (XAU/USD)": "GOLD", "NatGas (NG)": "NATGAS", "Oil (WTI)": "OIL"}
TIMEFRAME_LABELS = {"12 hr": "12h", "Daily": "daily", "Weekly": "weekly", "Monthly": "monthly"}
FEED_MODES = {"Spot Commodity (Sifting.io primary)": "spot", "ETF Proxy (Alpaca primary)": "etf"}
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


def format_number(value, suffix: str = "") -> str:
    return f"{value:,.2f}{suffix}" if isinstance(value, (int, float)) else "N/A"


def rows_to_csv(rows: list[dict]) -> bytes:
    output = io.StringIO(newline="")
    fields = list(dict.fromkeys(key for row in rows for key in row))
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig")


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
    st.caption(f"API: {API_BASE_URL}")
    if st.button("Refresh data"):
        st.rerun()
    monthly = []
    try:
        monthly = api_request("/api/v1/monthly-summary", {"symbol": symbol, "feed": feed}).get("months", [])
    except RuntimeError as exc:
        st.warning(str(exc))
    available_months = sorted({row["year_month"] for row in monthly if row.get("year_month")})
    month_map = {"All Months": None, **{m: m for m in available_months}}
    month = month_map[st.selectbox("Month Slice (UTC)", list(month_map), key=f"month_{symbol}_{feed}")]
    st.caption("Nguồn hiển thị là nguồn chính; pipeline có thể dùng Tiingo dự phòng.")
    if granularity == "weekly" and month:
        st.caption("Tuần được lọc theo tháng chứa thời điểm bắt đầu tuần (UTC).")

unit = "USD/share" if feed == "etf" else SPOT_UNITS[symbol]
feed_label = f"ETF • {ETF_TICKERS[symbol]}" if feed == "etf" else "SPOT"

with right:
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
        st.download_button("Tải dữ liệu giá CSV", rows_to_csv(points), file_name=f"prices_{symbol.lower()}_{feed}_{granularity}_{month or 'all'}.csv", mime="text/csv")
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
    st.caption("Monthly return: thay đổi từ giá mở đầu tháng đến giá đóng cuối tháng.")
    if monthly:
        st.table(monthly)
        st.download_button("Tải tổng hợp tháng CSV", rows_to_csv(monthly), file_name=f"monthly_summary_{symbol.lower()}_{feed}.csv", mime="text/csv")
    else:
        st.info("Chưa có dữ liệu tổng hợp theo tháng.")

    if health.get("llm_enabled"):
        if st.button("Generate Optional LLM Commentary"):
            try:
                result = api_request("/api/v1/analysis/llm", payload={"symbol": symbol, "feed": feed, "granularity": granularity, "month": month})
                commentary = result.get("commentary", "")
                if not result.get("enabled"):
                    st.info(commentary or "LLM chưa được bật.")
                elif not commentary or commentary.startswith("Optional LLM service "):
                    st.warning(commentary or "LLM chưa trả về bình luận.")
                else:
                    st.write(commentary)
            except RuntimeError as exc:
                st.warning(str(exc))
