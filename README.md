# Commodity ELT Pipeline & Analytics Dashboard (Gold / NatGas / Oil)

An end-to-end **Data Engineering & Analytics** project tracking global commodity markets (**Gold**, **Natural Gas**, **Crude Oil WTI**) across two non-mixing feed modes (`spot` via Sifting.io 5m max `Aug–Dec 2026` in real commodity units, and `etf` via Alpaca Markets from `Jan 1, 2026` in `USD/share`) and multiple timeframes (`12h`, `daily`, `weekly`, `monthly`).

Designed around a **strict 5-member team split**, frozen Data Contracts (`sql/00_schema.sql` & `api/schemas.py`), **3-layer PostgreSQL ELT**, **Apache Airflow orchestration**, and **Hybrid Free Cloud ($0)** deployment.

---

## Architecture (ELT 3-Layer + On-Demand Serving)

```mermaid
flowchart LR
    S["Market APIs<br/>Spot: Sifting.io (5m max)<br/>ETF: Alpaca (from Jan 1)<br/>+ Tiingo Fallback"] -->|"Airflow Task 1<br/>Pre-Fetch Quota Gate"| RAW["PostgreSQL: raw.*<br/>raw.commodity_prices_raw<br/>(Partitioned by feed_type)"]
    RAW -->|"Airflow Task 2<br/>SQL Dedup &amp; Clean"| CLEAN["PostgreSQL: clean.*<br/>clean.commodity_prices_hourly<br/>PK(symbol, feed_type, ts_utc)"]
    CLEAN -->|"Airflow Task 3<br/>SQL Rollups &amp; DQ"| MART["PostgreSQL: mart.*<br/>commodity_prices_agg (12h/D/W/M)<br/>monthly_summary (Spot 5m / ETF Jan 1+)"]
    MART -->|"REST JSON<br/>Read Only"| API["FastAPI Backend<br/>(Metrics + Optional LLM)"]
    API -->|"HTTP/JSON"| UI["Streamlit + Plotly UI<br/>(Gold / NatGas / Oil)"]
```

---

## 5-Person Folder Ownership Map

| Role | Member | Owned Paths | Branch |
|---|---|---|---|
| **Ingestion & Airflow** | Member 1 | `ingestion/`, `airflow/dags/commodity_elt_dag.py` (extract task) | `feat/m1-ingestion-airflow` |
| **ELT Cleaning & PostgreSQL** | Member 2 | `sql/` (queries), `transform/`, `airflow/dags/commodity_elt_dag.py` (transform/DQ tasks) | `feat/m2-elt-sql-cleaning` |
| **FastAPI & Quant Analysis** | Member 3 | `api/main.py`, `api/analysis.py`, `api/db.py`, `render.yaml` | `feat/m3-fastapi-analysis` |
| **Dashboard UI & Deploy** | Member 4 | `dashboard/app.py`, `dashboard/requirements.txt` | `feat/m4-streamlit-dashboard` |
| **Architect, Reviewer + Optional LLM** | Member 5 | Frozen contracts (`sql/00_schema.sql`, `api/schemas.py`), CI/PR reviews, `api/llm_optional.py` | `feat/m5-llm-optional` |

> **Contract Freeze Rule:** `sql/00_schema.sql`, `ingestion/config.py`, and `api/schemas.py` are **frozen contracts**. Any schema/field change requires an Architecture PR approved by Member 5 before editing downstream modules.

---

## Quickstart (Local Docker Compose)

1. Copy the environment template:
   ```bash
   cp .env.example .env
   ```
2. Fill in your free API keys in `.env` (`SIFTING_API_KEY`, `TIINGO_API_KEY`, and `ALPACA_API_KEY`/`ALPACA_SECRET_KEY`). Leave `LLM_API_KEY` blank unless enabling the optional LLM panel.
3. Start PostgreSQL (auto-initialized with `sql/00_schema.sql` & `sql/01_seed_sample.sql`), Airflow, FastAPI, and Streamlit:
   ```bash
   docker compose up -d --build
   ```
4. Open services locally:
   - **Airflow UI:** `http://localhost:8080` (`airflow` / `airflow`)
   - **FastAPI Docs:** `http://localhost:8000/docs`
   - **Streamlit Dashboard:** `http://localhost:8501`

## Run the dashboard with the deployed backend

The dashboard defaults to the deployed API at `https://commodity-elt-pipeline.onrender.com`, so no local database or API keys are needed to view its data.

```powershell
.\.venv\Scripts\python -m pip install -r dashboard/requirements.txt
.\.venv\Scripts\python -m streamlit run dashboard/app.py
```

Open `http://localhost:8501`. To use a different backend, set `API_BASE_URL` in the environment before starting Streamlit. Docker Compose explicitly uses its local API service instead.

---

## Hybrid Free Cloud ($0) Deployment Matrix (`Deployment -> involve team`)

| Service | Hosting Platform | Owner | Connection Target |
|---|---|---|---|
| **PostgreSQL (3-layer ELT)** | Neon or Supabase (Free Tier) | Member 2 | Managed `DATABASE_URL` |
| **Apache Airflow (Scheduler)** | Local Docker Compose / Cloud VM | Member 1 | Connects to Neon/Supabase `DATABASE_URL` |
| **FastAPI + Analysis API** | Render Web Service (`render.yaml`) | Member 3 | Connects to Neon/Supabase `DATABASE_URL` |
| **Streamlit Dashboard** | Streamlit Community Cloud | Member 4 | Calls Render `API_BASE_URL` |

See **[TEAM_TASKS.md](TEAM_TASKS.md)** for day-by-day tasks, branch workflow, and PR review rules.
