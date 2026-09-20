-- ============================================================
-- DynamiVest
-- Migration: 004_create_technical_features
--
-- Purpose:
--     Create Technical Feature Store table for deterministic,
--     pre-computed scale-invariant technical indicators.
-- ============================================================

CREATE TABLE IF NOT EXISTS technical_features (
    technical_feature_id BIGSERIAL PRIMARY KEY,

    company_id INTEGER NOT NULL
        REFERENCES companies(company_id),

    timeframe VARCHAR(10) NOT NULL DEFAULT '1d',
    feature_datetime TIMESTAMPTZ NOT NULL,

    -- Trend Features (Normalized Ratios)
    price_vs_ema20 NUMERIC(12,6),
    price_vs_ema50 NUMERIC(12,6),
    price_vs_ema200 NUMERIC(12,6),
    ema20_vs_ema50 NUMERIC(12,6),
    ema50_vs_ema200 NUMERIC(12,6),

    -- Momentum Features
    return_5d NUMERIC(12,6),
    return_20d NUMERIC(12,6),
    return_60d NUMERIC(12,6),
    rsi_14 NUMERIC(12,6),
    macd_histogram NUMERIC(12,6),

    -- Volatility & Risk Features
    atr_pct NUMERIC(12,6),
    volatility_20d NUMERIC(12,6),
    drawdown_252d NUMERIC(12,6),

    -- Volume Feature
    volume_ratio_20d NUMERIC(12,6),

    -- Metadata & Versioning
    calculation_version VARCHAR(10) NOT NULL DEFAULT 'v1',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_technical_features_company_period
        UNIQUE (company_id, timeframe, feature_datetime)
);

CREATE INDEX IF NOT EXISTS idx_technical_features_company_datetime
    ON technical_features(company_id, feature_datetime DESC);

CREATE INDEX IF NOT EXISTS idx_technical_features_datetime
    ON technical_features(feature_datetime);
