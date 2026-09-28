-- ============================================================
-- DynamiVest
-- Migration: 006_create_market_features
--
-- Purpose:
--     Create Market Feature Store tables for:
--     1. Index-level market features (14 features: Returns, Trend, Volatility & Risk)
--     2. Cross-index aggregate market breadth (6 features)
-- ============================================================

-- ============================================================
-- 1. MARKET INDEX FEATURES (Index-Level)
-- ============================================================

CREATE TABLE IF NOT EXISTS market_index_features (
    market_feature_id BIGSERIAL PRIMARY KEY,

    index_id BIGINT NOT NULL
        REFERENCES market_indexes(index_id),

    timeframe VARCHAR(10) NOT NULL DEFAULT '1d',
    feature_datetime TIMESTAMPTZ NOT NULL,

    -- A. Market Returns (5)
    market_return_1d NUMERIC(12,6),
    market_return_5d NUMERIC(12,6),
    market_return_21d NUMERIC(12,6),
    market_return_63d NUMERIC(12,6),
    market_return_126d NUMERIC(12,6),

    -- B. Market Trend (5)
    price_vs_ema20 NUMERIC(12,6),
    price_vs_ema50 NUMERIC(12,6),
    price_vs_ema200 NUMERIC(12,6),
    ema20_vs_ema50 NUMERIC(12,6),
    ema50_vs_ema200 NUMERIC(12,6),

    -- C. Volatility & Risk (4)
    market_volatility_20d NUMERIC(12,6),
    market_volatility_60d NUMERIC(12,6),
    market_atr_pct NUMERIC(12,6),
    market_drawdown_252d NUMERIC(12,6),

    -- Metadata & Versioning
    calculation_version VARCHAR(10) NOT NULL DEFAULT 'v1',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_market_index_features
        UNIQUE (index_id, timeframe, feature_datetime)
);

CREATE INDEX IF NOT EXISTS idx_market_index_features_lookup
    ON market_index_features(index_id, timeframe, feature_datetime DESC);

CREATE INDEX IF NOT EXISTS idx_market_index_features_datetime
    ON market_index_features(feature_datetime);


-- ============================================================
-- 2. MARKET BREADTH FEATURES (Cross-Index Market Aggregate)
-- ============================================================

CREATE TABLE IF NOT EXISTS market_breadth_features (
    breadth_feature_id BIGSERIAL PRIMARY KEY,

    timeframe VARCHAR(10) NOT NULL DEFAULT '1d',
    feature_datetime TIMESTAMPTZ NOT NULL,

    -- D. Cross-Index Market Breadth (7)
    indexes_positive_1d_pct NUMERIC(12,6),
    indexes_positive_5d_pct NUMERIC(12,6),
    indexes_positive_21d_pct NUMERIC(12,6),
    indexes_positive_63d_pct NUMERIC(12,6),
    indexes_positive_126d_pct NUMERIC(12,6),
    indexes_above_ema50_pct NUMERIC(12,6),
    indexes_above_ema200_pct NUMERIC(12,6),

    -- Audit Counts
    valid_indexes_count INTEGER,
    total_indexes_count INTEGER,

    -- Metadata & Versioning
    calculation_version VARCHAR(10) NOT NULL DEFAULT 'v1',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_market_breadth_features
        UNIQUE (timeframe, feature_datetime)
);

CREATE INDEX IF NOT EXISTS idx_market_breadth_features_datetime
    ON market_breadth_features(timeframe, feature_datetime DESC);


-- ============================================================
-- 3. UNIFIED VIEW FOR COMBINED QUERIES
-- ============================================================

CREATE OR REPLACE VIEW v_market_features AS
SELECT
    mif.market_feature_id,
    mif.index_id,
    mi.index_symbol,
    mi.index_name,
    mi.index_type,
    mi.index_sub_type,
    mif.timeframe,
    mif.feature_datetime,
    -- Index-level features
    mif.market_return_1d,
    mif.market_return_5d,
    mif.market_return_21d,
    mif.market_return_63d,
    mif.market_return_126d,
    mif.price_vs_ema20,
    mif.price_vs_ema50,
    mif.price_vs_ema200,
    mif.ema20_vs_ema50,
    mif.ema50_vs_ema200,
    mif.market_volatility_20d,
    mif.market_volatility_60d,
    mif.market_atr_pct,
    mif.market_drawdown_252d,
    -- Cross-index market breadth
    mbf.indexes_positive_1d_pct,
    mbf.indexes_positive_5d_pct,
    mbf.indexes_positive_21d_pct,
    mbf.indexes_positive_63d_pct,
    mbf.indexes_positive_126d_pct,
    mbf.indexes_above_ema50_pct,
    mbf.indexes_above_ema200_pct,
    mbf.valid_indexes_count AS breadth_valid_indexes_count,
    mif.calculation_version,
    mif.created_at,
    mif.updated_at
FROM market_index_features mif
JOIN market_indexes mi ON mif.index_id = mi.index_id
LEFT JOIN market_breadth_features mbf
    ON mif.timeframe = mbf.timeframe
    AND mif.feature_datetime = mbf.feature_datetime;
