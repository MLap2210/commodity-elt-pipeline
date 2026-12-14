-- =============================================================================
-- FROZEN CONTRACT: 3-Layer PostgreSQL ELT Schema + Ops Tracking
-- Owner: Member 5 (Architect) & Member 2 (PostgreSQL Administrator)
-- Changes require an Architecture PR before modifying downstream modules.
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS clean;
CREATE SCHEMA IF NOT EXISTS mart;
CREATE SCHEMA IF NOT EXISTS ops;

-- 1. RAW LAYER: Immutable API landing table (written by Member 1 via Airflow)
CREATE TABLE IF NOT EXISTS raw.commodity_prices_raw (
    id BIGSERIAL PRIMARY KEY,
    symbol VARCHAR(16) NOT NULL,               -- Canonical: GOLD, NATGAS, OIL
    feed_type VARCHAR(16) NOT NULL DEFAULT 'spot' CHECK (feed_type IN ('spot', 'etf')),
    source VARCHAR(32) NOT NULL,               -- sifting, alpaca, tiingo
    interval VARCHAR(16) NOT NULL,             -- 1h, 4h, 1day
    ts_utc TIMESTAMPTZ NOT NULL,
    open DOUBLE PRECISION,
    high DOUBLE PRECISION,
    low DOUBLE PRECISION,
    close DOUBLE PRECISION,
    volume DOUBLE PRECISION,
    raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_raw_symbol_feed_source_interval_ts UNIQUE (symbol, feed_type, source, interval, ts_utc)
);

CREATE INDEX IF NOT EXISTS idx_raw_symbol_ts
    ON raw.commodity_prices_raw (symbol, feed_type, ts_utc DESC);

-- 2. CLEAN LAYER: Deduplicated & validated UTC time-series (written by Member 2)
CREATE TABLE IF NOT EXISTS clean.commodity_prices_hourly (
    symbol VARCHAR(16) NOT NULL,
    feed_type VARCHAR(16) NOT NULL DEFAULT 'spot' CHECK (feed_type IN ('spot', 'etf')),
    ts_utc TIMESTAMPTZ NOT NULL,
    open DOUBLE PRECISION NOT NULL,
    high DOUBLE PRECISION NOT NULL,
    low DOUBLE PRECISION NOT NULL,
    close DOUBLE PRECISION NOT NULL,
    volume DOUBLE PRECISION NOT NULL DEFAULT 0,
    source_used VARCHAR(32) NOT NULL,
    is_imputed BOOLEAN NOT NULL DEFAULT FALSE,
    cleaned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (symbol, feed_type, ts_utc)
);

-- 3. MART LAYER: Dashboard & Analytics serving tables (read by Member 3 FastAPI)
CREATE TABLE IF NOT EXISTS mart.commodity_prices_agg (
    symbol VARCHAR(16) NOT NULL,
    feed_type VARCHAR(16) NOT NULL DEFAULT 'spot' CHECK (feed_type IN ('spot', 'etf')),
    granularity VARCHAR(16) NOT NULL CHECK (granularity IN ('12h', 'daily', 'weekly', 'monthly')),
    bucket_start_utc TIMESTAMPTZ NOT NULL,
    open DOUBLE PRECISION NOT NULL,
    high DOUBLE PRECISION NOT NULL,
    low DOUBLE PRECISION NOT NULL,
    close DOUBLE PRECISION NOT NULL,
    volume DOUBLE PRECISION NOT NULL DEFAULT 0,
    pct_change DOUBLE PRECISION,
    ma_7 DOUBLE PRECISION,
    volatility DOUBLE PRECISION,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (symbol, feed_type, granularity, bucket_start_utc)
);

CREATE INDEX IF NOT EXISTS idx_mart_agg_lookup
    ON mart.commodity_prices_agg (symbol, feed_type, granularity, bucket_start_utc DESC);

CREATE TABLE IF NOT EXISTS mart.monthly_summary (
    symbol VARCHAR(16) NOT NULL,
    feed_type VARCHAR(16) NOT NULL DEFAULT 'spot' CHECK (feed_type IN ('spot', 'etf')),
    year_month CHAR(7) NOT NULL,               -- Format: YYYY-MM (e.g., 2026-01)
    avg_close DOUBLE PRECISION NOT NULL,
    min_low DOUBLE PRECISION NOT NULL,
    max_high DOUBLE PRECISION NOT NULL,
    monthly_return_pct DOUBLE PRECISION,
    data_points INTEGER NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (symbol, feed_type, year_month)
);

-- 4. OPS LAYER: Pre-fetch API quota tracker & Airflow run audit log
CREATE TABLE IF NOT EXISTS ops.api_quota_log (
    provider VARCHAR(32) NOT NULL,
    usage_date DATE NOT NULL,
    call_count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (provider, usage_date)
);

CREATE TABLE IF NOT EXISTS ops.pipeline_runs (
    run_id BIGSERIAL PRIMARY KEY,
    dag_id VARCHAR(64) NOT NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ,
    status VARCHAR(16) NOT NULL,               -- running, success, failed
    rows_loaded INTEGER NOT NULL DEFAULT 0,
    notes TEXT
);
