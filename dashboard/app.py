"""Streamlit + Plotly Dashboard matching the whiteboard wireframe (Member 4 ownership).

Layout:
- Top Selector Bar: Gold / NatGas / Oil
- Left Column: Timeframe (`12 hr / Daily / Weekly / Monthly`) + Month slice (`Jan 2026 .. Apr`)
- Right Main Area: Interactive Price `Graph` + Quantitative `Analysis` + Optional `LLM` button
"""

from __future__ import annotations

import os

import httpx
import plotly.graph_objects as go
import streamlit as st

API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000").rstrip("/")

ASSET_LABELS = {
    "Gold (XAU/USD)": "GOLD",
    "NatGas (NG)": "NATGAS",
    "Oil (WTI)": "OIL",
}

TIMEFRAME_LABELS = {
    "12 hr": "12h",
    "Daily": "daily",
    "Weekly": "weekly",
    "Monthly": "monthly",
}

MONTH_OPTIONS = {
    "All Months": None,
    "Jan 2026": "2026-01",
    "Feb 2026": "2026-02",
    "Mar 2026": "2026-03",
    "Apr 2026": "2026-04",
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
    selected_tf_label = st.radio("Timeframe", list(TIMEFRAME_LABELS.keys()), index=1)
    granularity = TIMEFRAME_LABELS[selected_tf_label]

    selected_month_label = st.selectbox("Month Slice (2026)", list(MONTH_OPTIONS.keys()))
    year_month = MONTH_OPTIONS[selected_month_label]

with right_col:
    st.subheader(f"Graph — {selected_asset_label} ({selected_tf_label})")
    # TODO [Member 4]:
    # 1. Fetch `GET {API_BASE_URL}/api/v1/prices?symbol={symbol}&granularity={granularity}&month={year_month}`.
    # 2. Replace this placeholder chart with a Plotly Candlestick/Line + MA7 chart using real API `points`.
    fig = go.Figure()
    fig.update_layout(
        title=f"TODO [Member 4]: Render {symbol} ({granularity}) chart from {API_BASE_URL}",
        template="plotly_white",
        height=360,
    )
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Analysis")
    # TODO [Member 4]:
    # 1. Fetch `GET {API_BASE_URL}/api/v1/analysis` and `/api/v1/monthly-summary`.
    # 2. Display KPI metrics (Latest Close, Period Return %, Volatility, Trend Signal) & bullet summary.
    st.info(
        f"TODO [Member 4]: Connect to FastAPI at `{API_BASE_URL}/api/v1/analysis` "
        f"for {symbol} / {granularity}."
    )

    # Optional (OP) LLM panel — calls /api/v1/analysis/llm only on user click
    if st.button("Generate Optional LLM Commentary (OP)"):
        try:
            resp = httpx.post(
                f"{API_BASE_URL}/api/v1/analysis/llm",
                json={"symbol": symbol, "granularity": granularity, "month": year_month},
                timeout=15.0,
            )
            data = resp.json()
            if data.get("enabled"):
                st.success(data.get("commentary", ""))
            else:
                st.warning(data.get("commentary", "Optional LLM is currently disabled."))
        except Exception as exc:
            st.error(f"Could not reach API at {API_BASE_URL}: {exc}")
