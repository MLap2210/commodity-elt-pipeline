-- =============================================================================
-- Member 2 Ownership: Post-Transform Data Quality Checks
-- Airflow Task 4 executes this script after marts refresh.
-- =============================================================================

DO $$
DECLARE
    v_missing_mart_pairs    TEXT;
    v_missing_summary_pairs TEXT;
    v_bad_clean_prices      BIGINT;
    v_bad_clean_ohlc        BIGINT;
    v_bad_mart_prices       BIGINT;
    v_bad_mart_ohlc         BIGINT;
    v_bad_summary_rows      BIGINT;
    v_incomplete_granular   TEXT;
BEGIN
    -- 1. Every (symbol, feed_type) pair must have rows in mart.commodity_prices_agg
    SELECT string_agg(a.symbol || ':' || f.feed_type, ', ' ORDER BY a.symbol, f.feed_type)
    INTO v_missing_mart_pairs
    FROM (VALUES ('GOLD'), ('NATGAS'), ('OIL')) AS a(symbol)
    CROSS JOIN (VALUES ('spot'), ('etf')) AS f(feed_type)
    WHERE NOT EXISTS (
        SELECT 1
        FROM mart.commodity_prices_agg AS m
        WHERE m.symbol = a.symbol
          AND m.feed_type = f.feed_type
    );

    IF v_missing_mart_pairs IS NOT NULL THEN
        RAISE EXCEPTION 'DQ failed: missing (symbol, feed_type) in mart.commodity_prices_agg: %', v_missing_mart_pairs;
    END IF;

    -- 2. Every (symbol, feed_type) pair must have rows in mart.monthly_summary
    SELECT string_agg(a.symbol || ':' || f.feed_type, ', ' ORDER BY a.symbol, f.feed_type)
    INTO v_missing_summary_pairs
    FROM (VALUES ('GOLD'), ('NATGAS'), ('OIL')) AS a(symbol)
    CROSS JOIN (VALUES ('spot'), ('etf')) AS f(feed_type)
    WHERE NOT EXISTS (
        SELECT 1
        FROM mart.monthly_summary AS s
        WHERE s.symbol = a.symbol
          AND s.feed_type = f.feed_type
    );

    IF v_missing_summary_pairs IS NOT NULL THEN
        RAISE EXCEPTION 'DQ failed: missing (symbol, feed_type) in mart.monthly_summary: %', v_missing_summary_pairs;
    END IF;

    -- 3. Clean layer must have zero NULL/non-positive OHLC prices or negative volume
    SELECT COUNT(*)
    INTO v_bad_clean_prices
    FROM clean.commodity_prices_hourly
    WHERE open IS NULL OR open <= 0
       OR high IS NULL OR high <= 0
       OR low  IS NULL OR low  <= 0
       OR close IS NULL OR close <= 0
       OR volume IS NULL OR volume < 0;

    IF v_bad_clean_prices > 0 THEN
        RAISE EXCEPTION 'DQ failed: % invalid price/volume rows in clean.commodity_prices_hourly', v_bad_clean_prices;
    END IF;

    -- 4. Clean layer OHLC envelope invariant: high >= GREATEST(open, close) AND low <= LEAST(open, close)
    SELECT COUNT(*)
    INTO v_bad_clean_ohlc
    FROM clean.commodity_prices_hourly
    WHERE high < GREATEST(open, close)
       OR low  > LEAST(open, close);

    IF v_bad_clean_ohlc > 0 THEN
        RAISE EXCEPTION 'DQ failed: % rows violating OHLC bounds in clean.commodity_prices_hourly', v_bad_clean_ohlc;
    END IF;

    -- 5. Mart agg layer must have positive OHLC prices and valid OHLC bounds
    SELECT
        COUNT(*) FILTER (
            WHERE open <= 0 OR high <= 0 OR low <= 0 OR close <= 0 OR volume < 0
        ),
        COUNT(*) FILTER (
            WHERE high < GREATEST(open, close) OR low > LEAST(open, close)
        )
    INTO v_bad_mart_prices, v_bad_mart_ohlc
    FROM mart.commodity_prices_agg;

    IF v_bad_mart_prices > 0 OR v_bad_mart_ohlc > 0 THEN
        RAISE EXCEPTION 'DQ failed in mart.commodity_prices_agg (bad_prices=%, bad_ohlc=%)',
            v_bad_mart_prices, v_bad_mart_ohlc;
    END IF;

    -- 6. Monthly summary invariants
    SELECT COUNT(*)
    INTO v_bad_summary_rows
    FROM mart.monthly_summary
    WHERE avg_close <= 0
       OR min_low   <= 0
       OR max_high  <= 0
       OR max_high < min_low
       OR data_points <= 0;

    IF v_bad_summary_rows > 0 THEN
        RAISE EXCEPTION 'DQ failed: % invalid rows in mart.monthly_summary', v_bad_summary_rows;
    END IF;

    -- 7. When clean layer has rows for (symbol, feed_type), all 4 granularities must exist in mart
    SELECT string_agg(c.symbol || ':' || c.feed_type || ':' || g.granularity, ', ' ORDER BY c.symbol, c.feed_type, g.granularity)
    INTO v_incomplete_granular
    FROM (SELECT DISTINCT symbol, feed_type FROM clean.commodity_prices_hourly) AS c
    CROSS JOIN (VALUES ('12h'), ('daily'), ('weekly'), ('monthly')) AS g(granularity)
    WHERE NOT EXISTS (
        SELECT 1
        FROM mart.commodity_prices_agg AS m
        WHERE m.symbol = c.symbol
          AND m.feed_type = c.feed_type
          AND m.granularity = g.granularity
    );

    IF v_incomplete_granular IS NOT NULL THEN
        RAISE EXCEPTION 'DQ failed: missing mart granularities for cleaned pairs: %', v_incomplete_granular;
    END IF;
END $$;
