-- =============================================================================
-- Member 2 Ownership: Build Multi-Timeframe Mart & Monthly Summary Tables
-- Targets:
--   1. mart.commodity_prices_agg ('12h', 'daily', 'weekly', 'monthly')
--   2. mart.monthly_summary ('YYYY-MM' for Jan 2026, Feb, Mar, Apr...)
-- =============================================================================

-- TODO [Member 2]: Implement OHLCV aggregation rollups from `clean.commodity_prices_hourly`:
-- 1. 12h bucket: `date_trunc('day', ts_utc) + CASE WHEN EXTRACT(HOUR FROM ts_utc) >= 12 THEN INTERVAL '12 hours' ELSE INTERVAL '0 hours' END`
-- 2. Daily / Weekly / Monthly buckets via `date_trunc('day'|'week'|'month', ts_utc)`
-- 3. Compute bucket OHLC:
--    - open  = first value ordered by ts_utc ASC
--    - high  = MAX(high), low = MIN(low)
--    - close = last value ordered by ts_utc DESC
--    - volume = SUM(volume)
-- 4. Compute window indicators per (symbol, granularity):
--    - pct_change = (close - LAG(close)) / NULLIF(LAG(close), 0) * 100
--    - ma_7       = AVG(close) OVER (... ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)
--    - volatility = STDDEV_SAMP(pct_change) OVER (... ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)
-- 5. Upsert `mart.commodity_prices_agg` and `mart.monthly_summary`.

SELECT 1;
