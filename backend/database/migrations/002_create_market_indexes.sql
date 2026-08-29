-- ============================================================
-- DynamiVest
-- Migration 002
-- Market Index Data
--
-- Sources:
--   FinEdge Index Master
--   FinEdge Index Historical Market Price
--   FinEdge Index Constituents
-- ============================================================


-- ============================================================
-- 1. MARKET INDEX MASTER
-- ============================================================

CREATE TABLE market_indexes (
    index_id BIGSERIAL PRIMARY KEY,

    provider_id BIGINT NOT NULL
        REFERENCES data_providers(provider_id),

    index_symbol VARCHAR(50) NOT NULL,
    index_name VARCHAR(200) NOT NULL,

    index_type VARCHAR(50),
    index_sub_type VARCHAR(100),

    exchange VARCHAR(20),
    description TEXT,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_market_indexes_provider_symbol
        UNIQUE (provider_id, index_symbol)
);


-- ============================================================
-- 2. INDEX HISTORICAL PRICE
-- ============================================================

CREATE TABLE index_price_history (
    index_price_id BIGSERIAL PRIMARY KEY,

    index_id BIGINT NOT NULL
        REFERENCES market_indexes(index_id),

    provider_id BIGINT NOT NULL
        REFERENCES data_providers(provider_id),

    timeframe VARCHAR(20) NOT NULL,

    candle_datetime TIMESTAMPTZ NOT NULL,

    open_price NUMERIC(20,4),
    high_price NUMERIC(20,4),
    low_price NUMERIC(20,4),
    close_price NUMERIC(20,4),

    volume BIGINT,
    turnover NUMERIC(24,4),

    points_change NUMERIC(20,4),
    change_pct NUMERIC(12,6),

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_index_price_history
        UNIQUE (
            index_id,
            timeframe,
            candle_datetime
        )
);


-- ============================================================
-- 3. INDEX CONSTITUENTS
-- ============================================================

CREATE TABLE index_constituents (
    index_constituent_id BIGSERIAL PRIMARY KEY,

    index_id BIGINT NOT NULL
        REFERENCES market_indexes(index_id),

    company_id BIGINT NOT NULL
        REFERENCES companies(company_id),

    effective_from DATE NOT NULL,
    effective_to DATE,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_index_constituent_period
        UNIQUE (
            index_id,
            company_id,
            effective_from
        )
);


-- ============================================================
-- 4. INDEXES FOR QUERY PERFORMANCE
-- ============================================================

CREATE INDEX idx_index_price_history_index_datetime
    ON index_price_history (
        index_id,
        candle_datetime DESC
    );

CREATE INDEX idx_index_price_history_provider
    ON index_price_history (provider_id);

CREATE INDEX idx_index_constituents_index
    ON index_constituents (index_id);

CREATE INDEX idx_index_constituents_company
    ON index_constituents (company_id);

CREATE INDEX idx_market_indexes_symbol
    ON market_indexes (index_symbol);

CREATE INDEX idx_market_indexes_type
    ON market_indexes (index_type, index_sub_type);