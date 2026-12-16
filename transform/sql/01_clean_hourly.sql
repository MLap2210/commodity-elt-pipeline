-- =============================================================================
-- Member 2 Ownership: Transform Raw API Landing Rows -> Clean UTC Hourly Layer
-- Target table: clean.commodity_prices_hourly
-- =============================================================================

WITH normalized_raw AS (
    SELECT
        symbol,
        feed_type,
        date_trunc('hour', ts_utc AT TIME ZONE 'UTC') AT TIME ZONE 'UTC' AS hour_ts,
        open,
        high,
        low,
        close,
        GREATEST(COALESCE(volume, 0), 0) AS volume,
        source,
        ROW_NUMBER() OVER (
            PARTITION BY
                symbol,
                feed_type,
                date_trunc('hour', ts_utc AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
            ORDER BY
                CASE
                    WHEN feed_type = 'spot' AND source = 'sifting' THEN 1
                    WHEN feed_type = 'etf'  AND source = 'alpaca'  THEN 1
                    WHEN source = 'tiingo'                         THEN 2
                    ELSE 99
                END ASC,
                CASE interval
                    WHEN '1h'   THEN 1
                    WHEN '4h'   THEN 2
                    WHEN '1day' THEN 3
                    ELSE 99
                END ASC,
                ingested_at DESC,
                id DESC
        ) AS rn
    FROM raw.commodity_prices_raw
    WHERE symbol IN ('GOLD', 'NATGAS', 'OIL')
      AND feed_type IN ('spot', 'etf')
      AND open  IS NOT NULL AND open  > 0
      AND high  IS NOT NULL AND high  > 0
      AND low   IS NOT NULL AND low   > 0
      AND close IS NOT NULL AND close > 0
      AND high >= GREATEST(open, close)
      AND low  <= LEAST(open, close)
)
INSERT INTO clean.commodity_prices_hourly (
    symbol,
    feed_type,
    ts_utc,
    open,
    high,
    low,
    close,
    volume,
    source_used,
    is_imputed,
    cleaned_at
)
SELECT
    symbol,
    feed_type,
    hour_ts AS ts_utc,
    open,
    high,
    low,
    close,
    volume,
    source AS source_used,
    FALSE AS is_imputed,
    NOW() AS cleaned_at
FROM normalized_raw
WHERE rn = 1
ON CONFLICT (symbol, feed_type, ts_utc) DO UPDATE SET
    open        = EXCLUDED.open,
    high        = EXCLUDED.high,
    low         = EXCLUDED.low,
    close       = EXCLUDED.close,
    volume      = EXCLUDED.volume,
    source_used = EXCLUDED.source_used,
    is_imputed  = EXCLUDED.is_imputed,
    cleaned_at  = NOW()
WHERE (
    clean.commodity_prices_hourly.open,
    clean.commodity_prices_hourly.high,
    clean.commodity_prices_hourly.low,
    clean.commodity_prices_hourly.close,
    clean.commodity_prices_hourly.volume,
    clean.commodity_prices_hourly.source_used,
    clean.commodity_prices_hourly.is_imputed
) IS DISTINCT FROM (
    EXCLUDED.open,
    EXCLUDED.high,
    EXCLUDED.low,
    EXCLUDED.close,
    EXCLUDED.volume,
    EXCLUDED.source_used,
    EXCLUDED.is_imputed
);
