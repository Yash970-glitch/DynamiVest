-- ============================================================================
-- Migration: 010_create_risk_free_rates_table.sql
-- Description: Creates table for Risk-Free Rates (Indian G-Sec benchmark yields)
--              and registers Reserve Bank of India in data_providers.
-- ============================================================================

-- 1. Ensure Reserve Bank of India is registered as a data provider
INSERT INTO data_providers (provider_name, provider_type, website, description)
VALUES (
    'Reserve Bank of India',
    'Central Bank',
    'https://www.rbi.org.in',
    'Official central bank and monetary authority of India, publishing benchmark G-Sec par yields and interest rates.'
)
ON CONFLICT (provider_name) DO NOTHING;

-- 2. Create risk_free_rates table
CREATE TABLE IF NOT EXISTS risk_free_rates (
    rate_id BIGSERIAL PRIMARY KEY,
    yield_date DATE NOT NULL,
    instrument VARCHAR(20) NOT NULL DEFAULT 'GSEC',
    tenor VARCHAR(10) NOT NULL DEFAULT '10Y',
    yield_percent NUMERIC(6, 4) NOT NULL,
    provider_id BIGINT REFERENCES data_providers(provider_id),
    source VARCHAR(50) NOT NULL DEFAULT 'RBI_WSS',
    retrieved_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_instrument_tenor_date UNIQUE (instrument, tenor, yield_date)
);

-- 3. Indexes for fast time-series queries and lookups
CREATE INDEX IF NOT EXISTS idx_risk_free_rates_lookup 
ON risk_free_rates(instrument, tenor, yield_date DESC);

CREATE INDEX IF NOT EXISTS idx_risk_free_rates_date 
ON risk_free_rates(yield_date DESC);
