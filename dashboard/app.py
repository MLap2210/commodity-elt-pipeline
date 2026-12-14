"""Streamlit + Plotly Dashboard matching the whiteboard wireframe (Member 4 ownership).

Layout:
- Top Selector Bar: Gold / NatGas / Oil
- Left Column:
  - Graph Feed Mode (`spot`: Sifting.io 5m max vs `etf`: Alpaca USD/share from Jan 1)
  - Timeframe (`12 hr / Daily / Weekly / Monthly`)
  - Dynamic Month slice matching selected feed
- Right Main Area: Interactive Price `Graph` + Quantitative `Analysis` + Optional `LLM` button
"""

from __future__ import annotations

import os

import httpx
import plotly.graph_objects as go
import streamlit as st

API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000").rstrip("/")

ASSET_LABELS = {
    "Gold": "GOLD",
    "NatGas": "NATGAS",
    "Oil": "OIL",
}

FEED_MODES = {
    "Spot Commodity (Sifting.io • 5m max)": "spot",
    "ETF Proxy (Alpaca • From Jan 1)": "etf",
}

SPOT_MONTH_OPTIONS = {
    "All (5m max)": None,
    "Aug 2026": "2026-08",
    "Sep 2026": "2026-09",
    "Oct 2026": "2026-10",
    "Nov 2026": "2026-11",
    "Dec 2026": "2026-12",
}

ETF_MONTH_OPTIONS = {
    "All (From Jan 1)": None,
    "Jan 2026": "2026-01",
    "Feb 2026": "2026-02",
    "Mar 2026": "2026-03",
    "Apr 2026": "2026-04",
    "May 2026": "2026-05",
    "Jun 2026": "2026-06",
    "Jul 2026": "2026-07",
    "Aug 2026": "2026-08",
    "Sep 2026": "2026-09",
    "Oct 2026": "2026-10",
    "Nov 2026": "2026-11",
    "Dec 2026": "2026-12",
}

TIMEFRAME_LABELS = {
    "12 hr": "12h",
    "Daily": "daily",
    "Weekly": "weekly",
    "Monthly": "monthly",
}

st.set_page_config(page_title="Commodity ELT Dashboard", layout="wide")
st.title("Gold / NatGas / Oil — ELT Market Dashboard")

# Top Asset Switcher Bar (matching wireframe top row)
selected_asset_label = st.radio(
    "Select Commodity",
    list(ASSET_LABELS.keys()),
    horizontal=True,
)
symbol = ASSET_LABELS[selected_asset_label]

left_col, right_col = st.columns([1, 3], gap="large")

with left_col:
    st.subheader("Filters")
    selected_feed_label = st.radio("Graph Feed Mode", list(FEED_MODES.keys()), index=0)
    feed = FEED_MODES[selected_feed_label]

    selected_tf_label = st.radio("Timeframe", list(TIMEFRAME_LABELS.keys()), index=1)
    granularity = TIMEFRAME_LABELS[selected_tf_label]

    month_map = SPOT_MONTH_OPTIONS if feed == "spot" else ETF_MONTH_OPTIONS
    selected_month_label = st.selectbox("Month Slice (2026)", list(month_map.keys()))
    year_month = month_map[selected_month_label]

unit_hint = "USD/share (ETF)" if feed == "etf" else "Real Spot Unit"

with right_col:
    st.subheader(f"Graph — {selected_asset_label} [{feed.upper()} • {unit_hint}] ({selected_tf_label})")
    # TODO [Member 4]:
    # 1. Fetch `GET {API_BASE_URL}/api/v1/prices?symbol={symbol}&feed={feed}&granularity={granularity}&month={year_month}`
    #    using `httpx.get(..., timeout=60.0)` to allow Render Free-tier cold starts.
    # 2. Replace this placeholder chart with a Plotly Candlestick/Line + MA7 chart using real API `points`
    #    and label the y-axis with `data["unit"]` (e.g., USD/oz or USD/share).
    fig = go.Figure()
    fig.update_layout(
        title=f"TODO [Member 4]: Render {symbol} ({feed}, {granularity}) chart from {API_BASE_URL}",
        template="plotly_white",
        height=360,
    )
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Analysis")
    # TODO [Member 4]:
    # 1. Fetch `GET {API_BASE_URL}/api/v1/analysis?symbol={symbol}&feed={feed}&granularity={granularity}&month={year_month}`
    #    and `/api/v1/monthly-summary?symbol={symbol}&feed={feed}` (timeout=60.0 for Render cold starts).
    # 2. Display KPI metrics (Latest Close + unit, Period Return %, Volatility, Trend Signal) & bullet summary.
    st.info(
        f"TODO [Member 4]: Connect to FastAPI at `{API_BASE_URL}/api/v1/analysis` "
        f"for {symbol} / {feed} / {granularity}."
    )

    # Optional (OP) LLM panel — calls /api/v1/analysis/llm only on user click
    if st.button("Generate Optional LLM Commentary (OP)"):
        try:
            resp = httpx.post(
                f"{API_BASE_URL}/api/v1/analysis/llm",
                json={"symbol": symbol, "feed": feed, "granularity": granularity, "month": year_month},
                timeout=60.0,
            )
            data = resp.json()
            if data.get("enabled"):
                st.success(data.get("commentary", ""))
            else:
                st.warning(data.get("commentary", "Optional LLM is currently disabled."))
        except Exception as exc:
            st.error(f"Could not reach API at {API_BASE_URL}: {exc}")
