# 5-Person Team Playbook & 10-Day Sprint Plan

This repository is structured so **all 5 members work in parallel from Day 1** without blocking each other or overloading one person.

---

## 1. Golden Rules (Anti-Bottleneck & Fair Contribution)

1. **Contracts First:** `sql/00_schema.sql`, `ingestion/config.py`, and `api/schemas.py` are already frozen. Never rename a table, column, or JSON key unilaterally.
2. **Develop Against Seed Data on Day 1:** `sql/01_seed_sample.sql` pre-populates `mart.commodity_prices_agg` and `mart.monthly_summary` for both `'spot'` (`2026-08`–`2026-12`) and `'etf'` (`2026-01`–`2026-04`). Members 3 & 4 do **NOT** wait for Members 1 & 2 to finish Ingestion!
3. **One Role = One Branch:** Every member works strictly inside their assigned branch and folder(s).
4. **Architect Review Policy (Member 5):** Member 5 **only** reviews PRs for contract compatibility, CI status, and code cleanliness — **Member 5 does not write or rewrite features for other members.** Failing CI or contract mismatches go back to the PR author to fix.
5. **`LLM` is Strictly Optional (`OP`):** Complete and deploy the core pipeline (`Source → Airflow → PostgreSQL → FastAPI → Streamlit`) first before enabling `/api/v1/analysis/llm`.

---

## 2. Role Charter, Branches & Definition of Done

### Member 1 — Data Ingestion & Apache Airflow
- **Branch:** `feat/m1-ingestion-airflow`
- **Files:** `ingestion/connectors/sifting.py`, `ingestion/connectors/alpaca.py`, `ingestion/connectors/fallback_provider.py`, `ingestion/loader.py`, Task 1 (`extract_and_load_raw`) in `airflow/dags/commodity_elt_dag.py`
- **Definition of Done:**
  - Implements `check_and_increment_quota()` against `ops.api_quota_log` **before** outbound HTTP calls.
  - Fetches `1h` OHLCV data for **Spot** (`feed_type="spot"`: Sifting.io `XAUUSD`, `WTIUSD`, `NATGAS`, 5-month max window from `2026-08-01`) AND **ETF Proxy** (`feed_type="etf"`: Alpaca `GLD`, `USO`, `UNG`, `USD/share` from `2026-01-01`) with Tiingo fallback without mixing units.
  - Idempotently upserts `RawPriceRecord` dicts into `raw.commodity_prices_raw` (`ON CONFLICT DO NOTHING`) and logs runs to `ops.pipeline_runs`.
  - Runs the Airflow DAG successfully locally pointing to shared Neon/Supabase `DATABASE_URL`.

### Member 2 — ELT Cleaning, PostgreSQL & Data Quality
- **Branch:** `feat/m2-elt-sql-cleaning`
- **Files:** `transform/sql/01_clean_hourly.sql`, `transform/sql/02_build_marts.sql`, `transform/sql/03_quality_checks.sql`, `transform/runner.py`, Tasks 2–4 in `airflow/dags/commodity_elt_dag.py`
- **Definition of Done:**
  - Provisions the shared **Neon / Supabase** PostgreSQL instance and executes `sql/00_schema.sql`.
  - Cleans `raw.commodity_prices_raw` → `clean.commodity_prices_hourly` partitioned strictly by `(symbol, feed_type, ts_utc)` so Spot and ETF prices never mix.
  - Builds SQL rollups into `mart.commodity_prices_agg` and `mart.monthly_summary` grouped by `(symbol, feed_type)` for all 4 granularities (`12h`, `daily`, `weekly`, `monthly`).
  - Implements SQL data quality checks (zero duplicate PKs, fresh row count check, no NULL close prices).

### Member 3 — FastAPI Backend, Quantitative Analysis & Render Deploy
- **Branch:** `feat/m3-fastapi-analysis`
- **Files:** `api/db.py`, `api/analysis.py`, `api/main.py`, `render.yaml`
- **Definition of Done:**
  - Implements DB queries in `api/db.py` filtering `mart.*` by `symbol` + `feed_type` (`spot` or `etf`).
  - Computes real quantitative analysis metrics in `api/analysis.py` (period return %, moving average trend, rolling volatility, min/max range, insight bullets) with matching `unit`.
  - Wires `/api/v1/prices`, `/api/v1/monthly-summary`, and `/api/v1/analysis` (supporting `?feed=spot|etf`) strictly matching Pydantic models in `api/schemas.py`.
  - Deploys FastAPI publicly on **Render** (`render.yaml`) connected to Neon/Supabase and shares the live base URL with Member 4.

### Member 4 — Streamlit Dashboard & Cloud Deployment
- **Branch:** `feat/m4-streamlit-dashboard`
- **Files:** `dashboard/app.py`, `dashboard/requirements.txt`
- **Definition of Done:**
  - Builds the dashboard matching the whiteboard wireframe:
    - Top bar selector: **Gold / NatGas / Oil**
    - Left controls: **Graph Feed Mode** (`Spot: Sifting.io 5m max` vs `ETF: Alpaca from Jan 1 USD/share`), Timeframe (**12 hr / Daily / Weekly / Monthly**) + Dynamic Month filter
    - Right main area: Interactive Plotly candlestick/line **Graph** (labeled with `unit`), Quantitative **Analysis** cards, and an optional **LLM Commentary** button (gracefully hidden/disabled if `enabled=False`).
  - Calls Member 3's FastAPI URL via `API_BASE_URL` (use `timeout=60.0` for Render cold starts; zero DB credentials in UI code!).
  - Deploys publicly on **Streamlit Community Cloud**.

### Member 5 (Architect / Reviewer + Optional LLM)
- **Branch:** `feat/m5-llm-optional`
- **Files:** Frozen contracts (`sql/00_schema.sql`, `api/schemas.py`, `ingestion/config.py`), `.github/workflows/ci.yml`, `tests/test_contracts.py`, `api/llm_optional.py`
- **Definition of Done:**
  - Sets up repo, protects `main` branch (require PR + passing CI), walks team through contracts on Day 1.
  - Reviews PRs from Members 1–4.
  - Implements optional `generate_llm_commentary()` in `api/llm_optional.py` once core services are live.

---

## 3. 10-Day Sprint Timeline (1–2 Weeks)

| Days | Milestone | Parallel Workstreams |
|---|---|---|
| **Days 1–2** | **Setup & Seed** | M5 creates repo + CI; M2 creates Neon/Supabase PG + runs `00_schema.sql` & `01_seed_sample.sql`; all members run `docker compose up` locally and test API keys. |
| **Days 3–5** | **Core Parallel Build** | M1 finishes connectors + `loader.py`; M2 finishes `01_clean_hourly.sql` + `02_build_marts.sql`; M3 builds FastAPI endpoints against seed data; M4 builds Streamlit wireframe against seed FastAPI. |
| **Days 6–8** | **Integration & Cloud Deploy** | M1 + M2 run full Airflow DAG into cloud PG (real API data replaces seed); M3 deploys API on Render; M4 deploys UI on Streamlit Cloud pointed at Render. |
| **Days 9–10** | **QA, Optional LLM & Demo** | M2 finalizes DQ checks; M5 connects optional LLM commentary; full team runs end-to-end live demo rehearsal & prepares slides per member. |

---

## 4. PR Review Checklist (For Member 5)

Before approving any PR into `main`:
- [ ] Only touched files belonging to your assigned role?
- [ ] GitHub Actions CI (`py_compile` + `pytest tests/test_contracts.py`) is **green**?
- [ ] No hardcoded API keys or `.env` files committed?
- [ ] Output matches frozen `sql/00_schema.sql` / `api/schemas.py`?
