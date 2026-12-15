-- =============================================================================
-- Member 2 Ownership: Build Multi-Timeframe Mart & Monthly Summary Tables
-- Targets:
--   1. mart.commodity_prices_agg ('12h', 'daily', 'weekly', 'monthly')
--   2. mart.monthly_summary ('YYYY-MM' for Jan 2026, Feb, Mar, Apr...)
-- =============================================================================

-- 1. Multi-timeframe OHLCV + quantitative indicators rollup (partitioned by symbol & feed_type)
WITH bucketed AS (
    SELECT
        c.symbol,
        c.feed_type,
        g.granularity,
        CASE g.granularity
            WHEN '12h' THEN
                date_trunc('day', c.ts_utc AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
                + CASE
                    WHEN EXTRACT(HOUR FROM c.ts_utc AT TIME ZONE 'UTC') >= 12
                    THEN INTERVAL '12 hours'
                    ELSE INTERVAL '0 hours'
                  END
            WHEN 'daily'   THEN date_trunc('day', c.ts_utc AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
            WHEN 'weekly'  THEN date_trunc('week', c.ts_utc AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
            WHEN 'monthly' THEN date_trunc('month', c.ts_utc AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
        END AS bucket_start_utc,
        c.ts_utc,
        c.open,
        c.high,
        c.low,
        c.close,
        c.volume
    FROM clean.commodity_prices_hourly AS c
    CROSS JOIN (
        VALUES ('12h'), ('daily'), ('weekly'), ('monthly')
    ) AS g(granularity)
),
ohlcv AS (
    SELECT
        symbol,
        feed_type,
        granularity,
        bucket_start_utc,
        (ARRAY_AGG(open ORDER BY ts_utc ASC))[1] AS open,
        MAX(high) AS high,
        MIN(low) AS low,
        (ARRAY_AGG(close ORDER BY ts_utc DESC))[1] AS close,
        SUM(volume) AS volume
    FROM bucketed
    GROUP BY symbol, feed_type, granularity, bucket_start_utc
),
with_returns AS (
    SELECT
        symbol,
        feed_type,
        granularity,
        bucket_start_utc,
        open,
        high,
        low,
        close,
        volume,
        ROUND(
            (
                (close - LAG(close) OVER w)
                / NULLIF(LAG(close) OVER w, 0)
                * 100.0
            )::numeric,
            4
        )::double precision AS pct_change,
        ROUND(
            AVG(close) OVER (
                PARTITION BY symbol, feed_type, granularity
                ORDER BY bucket_start_utc
                ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
            )::numeric,
            4
        )::double precision AS ma_7
    FROM ohlcv
    WINDOW w AS (PARTITION BY symbol, feed_type, granularity ORDER BY bucket_start_utc)
),
with_indicators AS (
    SELECT
        symbol,
        feed_type,
        granularity,
        bucket_start_utc,
        open,
        high,
        low,
        close,
        volume,
        pct_change,
        ma_7,
        ROUND(
            STDDEV_SAMP(pct_change) OVER (
                PARTITION BY symbol, feed_type, granularity
                ORDER BY bucket_start_utc
                ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
            )::numeric,
            4
        )::double precision AS volatility
    FROM with_returns
)
INSERT INTO mart.commodity_prices_agg (
    symbol,
    feed_type,
    granularity,
    bucket_start_utc,
    open,
    high,
    low,
    close,
    volume,
    pct_change,
    ma_7,
    volatility,
    updated_at
)
SELECT
    symbol,
    feed_type,
    granularity,
    bucket_start_utc,
    open,
    high,
    low,
    close,
    volume,
    pct_change,
    ma_7,
    volatility,
    NOW()
FROM with_indicators
ON CONFLICT (symbol, feed_type, granularity, bucket_start_utc) DO UPDATE SET
    open       = EXCLUDED.open,
    high       = EXCLUDED.high,
    low        = EXCLUDED.low,
    close      = EXCLUDED.close,
    volume     = EXCLUDED.volume,
    pct_change = EXCLUDED.pct_change,
    ma_7       = EXCLUDED.ma_7,
    volatility = EXCLUDED.volatility,
    updated_at = NOW()
WHERE (
    mart.commodity_prices_agg.open,
    mart.commodity_prices_agg.high,
    mart.commodity_prices_agg.low,
    mart.commodity_prices_agg.close,
    mart.commodity_prices_agg.volume,
    mart.commodity_prices_agg.pct_change,
    mart.commodity_prices_agg.ma_7,
    mart.commodity_prices_agg.volatility
) IS DISTINCT FROM (
    EXCLUDED.open,
    EXCLUDED.high,
    EXCLUDED.low,
    EXCLUDED.close,
    EXCLUDED.volume,
    EXCLUDED.pct_change,
    EXCLUDED.ma_7,
    EXCLUDED.volatility
);

-- 2. Monthly summary slices (YYYY-MM) partitioned by symbol & feed_type
WITH monthly_base AS (
    SELECT
        symbol,
        feed_type,
        to_char(ts_utc AT TIME ZONE 'UTC', 'YYYY-MM')::char(7) AS year_month,
        ROUND(AVG(close)::numeric, 4)::double precision AS avg_close,
        MIN(low) AS min_low,
        MAX(high) AS max_high,
        (ARRAY_AGG(open ORDER BY ts_utc ASC))[1] AS first_open,
        (ARRAY_AGG(close ORDER BY ts_utc DESC))[1] AS last_close,
        COUNT(*)::integer AS data_points
    FROM clean.commodity_prices_hourly
    GROUP BY symbol, feed_type, to_char(ts_utc AT TIME ZONE 'UTC', 'YYYY-MM')
)
INSERT INTO mart.monthly_summary (
    symbol,
    feed_type,
    year_month,
    avg_close,
    min_low,
    max_high,
    monthly_return_pct,
    data_points,
    updated_at
)
SELECT
    symbol,
    feed_type,
    year_month,
    avg_close,
    min_low,
    max_high,
    ROUND(
        (
            (last_close - first_open)
            / NULLIF(first_open, 0)
            * 100.0
        )::numeric,
        4
    )::double precision AS monthly_return_pct,
    data_points,
    NOW()
FROM monthly_base
ON CONFLICT (symbol, feed_type, year_month) DO UPDATE SET
    avg_close          = EXCLUDED.avg_close,
    min_low            = EXCLUDED.min_low,
    max_high           = EXCLUDED.max_high,
    monthly_return_pct = EXCLUDED.monthly_return_pct,
    data_points        = EXCLUDED.data_points,
    updated_at         = NOW()
WHERE (
    mart.monthly_summary.avg_close,
    mart.monthly_summary.min_low,
    mart.monthly_summary.max_high,
    mart.monthly_summary.monthly_return_pct,
    mart.monthly_summary.data_points
) IS DISTINCT FROM (
    EXCLUDED.avg_close,
    EXCLUDED.min_low,
    EXCLUDED.max_high,
    EXCLUDED.monthly_return_pct,
    EXCLUDED.data_points
);
