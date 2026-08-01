CREATE TABLE price_history (
    price_id SERIAL PRIMARY KEY,

    -- Company Reference
    company_id INTEGER NOT NULL
        REFERENCES companies(company_id),

    -- Data Provider
    provider_id INTEGER NOT NULL
        REFERENCES data_providers(provider_id),

    -- Time Information
    timeframe VARCHAR(10) NOT NULL,
    candle_datetime TIMESTAMPTZ NOT NULL,

    -- OHLCV Data
    open_price NUMERIC(12,4) NOT NULL,
    high_price NUMERIC(12,4) NOT NULL,
    low_price NUMERIC(12,4) NOT NULL,
    close_price NUMERIC(12,4) NOT NULL,
    adjusted_close NUMERIC(12,4),

    volume BIGINT,

    -- Audit Fields
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    -- Prevent Duplicate Candles
    CONSTRAINT uq_price_history
        UNIQUE (
            company_id,
            timeframe,
            candle_datetime
        )
);

-- Indexes
CREATE INDEX idx_price_history_company
    ON price_history(company_id);

CREATE INDEX idx_price_history_datetime
    ON price_history(candle_datetime);

CREATE INDEX idx_price_history_timeframe
    ON price_history(timeframe);