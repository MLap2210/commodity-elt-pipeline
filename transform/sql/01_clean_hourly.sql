-- =============================================================================
-- Member 2 Ownership: Transform Raw API Landing Rows -> Clean UTC Hourly Layer
-- Target table: clean.commodity_prices_hourly
-- =============================================================================

-- TODO [Member 2]: Implement idempotent cleaning & deduplication SQL partitioned by (symbol, feed_type):
-- 1. Truncate `ts_utc` to hour: `date_trunc('hour', ts_utc AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'`
-- 2. Partition strictly by `(symbol, feed_type, hour_ts)` so `spot` and `etf` never mix!
--    Prioritize provider order: `sifting` (for spot) / `alpaca` (for etf) > `tiingo`
--    using `ROW_NUMBER() OVER (PARTITION BY symbol, feed_type, hour_ts ORDER BY priority, ingested_at DESC)`
-- 3. Filter invalid anomalies: `close IS NOT NULL AND close > 0 AND high >= low`
-- 4. Upsert into `clean.commodity_prices_hourly` via
--    `ON CONFLICT (symbol, feed_type, ts_utc) DO UPDATE SET ...`

SELECT 1;
