-- =============================================================================
-- Member 2 Ownership: Transform Raw API Landing Rows -> Clean UTC Hourly Layer
-- Target table: clean.commodity_prices_hourly
-- =============================================================================

-- TODO [Member 2]: Implement idempotent cleaning & deduplication SQL:
-- 1. Truncate `ts_utc` to hour: `date_trunc('hour', ts_utc AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'`
-- 2. Prioritize provider order per (symbol, ts_utc): twelve_data > fmp > tiingo
--    using `ROW_NUMBER() OVER (PARTITION BY symbol, hour_ts ORDER BY priority, ingested_at DESC)`
-- 3. Filter invalid anomalies: `close IS NOT NULL AND close > 0 AND high >= low`
-- 4. Upsert into `clean.commodity_prices_hourly` via
--    `ON CONFLICT (symbol, ts_utc) DO UPDATE SET ...`

SELECT 1;
