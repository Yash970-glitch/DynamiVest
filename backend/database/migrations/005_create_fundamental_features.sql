-- ============================================================
-- DynamiVest
-- Migration: 005_create_fundamental_features
--
-- Purpose:
--     Create Fundamental Feature Store table for derived,
--     precomputed financial features across 5 groups:
--     Growth, Profitability, Financial Strength, Cash Flow,
--     and Operating Efficiency.
-- ============================================================

CREATE TABLE IF NOT EXISTS fundamental_features (
    fundamental_feature_id BIGSERIAL PRIMARY KEY,

    company_id INTEGER NOT NULL
        REFERENCES companies(company_id),

    period_type VARCHAR(20) NOT NULL, -- 'quarterly', 'annual'
    fiscal_year INTEGER,
    fiscal_quarter VARCHAR(10),       -- 'Q1', 'Q2', 'Q3', 'Q4', 'FY'
    period_start_date DATE,
    period_end_date DATE NOT NULL,
    result_date DATE,

    -- A. Growth Features (15)
    revenue_qoq_growth NUMERIC(12,6),
    revenue_yoy_growth NUMERIC(12,6),
    revenue_ttm_growth NUMERIC(12,6),
    ebitda_qoq_growth NUMERIC(12,6),
    ebitda_yoy_growth NUMERIC(12,6),
    ebitda_ttm_growth NUMERIC(12,6),
    ebit_qoq_growth NUMERIC(12,6),
    ebit_yoy_growth NUMERIC(12,6),
    ebit_ttm_growth NUMERIC(12,6),
    pat_qoq_growth NUMERIC(12,6),
    pat_yoy_growth NUMERIC(12,6),
    pat_ttm_growth NUMERIC(12,6),
    eps_qoq_growth NUMERIC(12,6),
    eps_yoy_growth NUMERIC(12,6),
    eps_ttm_growth NUMERIC(12,6),

    -- B. Profitability Features (7)
    gross_margin NUMERIC(12,6),
    ebitda_margin NUMERIC(12,6),
    ebit_margin NUMERIC(12,6),
    pat_margin NUMERIC(12,6),
    roe NUMERIC(12,6),
    roce NUMERIC(12,6),
    roa NUMERIC(12,6),

    -- C. Financial Strength Features (5)
    debt_to_equity NUMERIC(12,6),
    net_debt_to_ebitda NUMERIC(12,6),
    interest_coverage NUMERIC(12,6),
    current_ratio NUMERIC(12,6),
    cash_to_debt NUMERIC(12,6),

    -- D. Cash-Flow Quality Features (6)
    cfo_to_pat NUMERIC(12,6),
    fcf NUMERIC(18,2),
    fcf_to_pat NUMERIC(12,6),
    cfo_margin NUMERIC(12,6),
    cfo_yoy_growth NUMERIC(12,6),
    fcf_yoy_growth NUMERIC(12,6),

    -- E. Operating Efficiency Features (4)
    asset_turnover NUMERIC(12,6),
    receivable_days NUMERIC(12,2),
    inventory_days NUMERIC(12,2),
    payable_days NUMERIC(12,2),

    -- Metadata & Versioning
    calculation_version VARCHAR(10) NOT NULL DEFAULT 'v1',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_fundamental_features_company_period
        UNIQUE (company_id, period_type, period_end_date)
);

CREATE INDEX IF NOT EXISTS idx_fundamental_features_company_date
    ON fundamental_features(company_id, period_end_date DESC);

CREATE INDEX IF NOT EXISTS idx_fundamental_features_period_type
    ON fundamental_features(period_type);
