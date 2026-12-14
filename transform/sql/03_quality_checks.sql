-- =============================================================================
-- Member 2 Ownership: Post-Transform Data Quality Checks
-- Airflow Task 4 executes this script after marts refresh.
-- =============================================================================

-- TODO [Member 2]: Return/assert key data quality metrics, for example:
-- 1. Verify each asset ('GOLD', 'NATGAS', 'OIL') has rows in `mart.commodity_prices_agg`
--    for BOTH feeds ('spot' and 'etf')
-- 2. Verify zero NULL/non-positive prices in `clean.commodity_prices_hourly`
-- 3. Verify `high >= GREATEST(open, close) AND low <= LEAST(open, close)` across all clean & mart rows
-- Tip: Wrap assertions in a DO $$ BEGIN IF (...) THEN RAISE EXCEPTION ...; END IF; END $$; block

SELECT COUNT(*) AS agg_rows FROM mart.commodity_prices_agg;
