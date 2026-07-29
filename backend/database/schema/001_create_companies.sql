CREATE TABLE companies (
    company_id SERIAL PRIMARY KEY,

    -- Company Information
    symbol VARCHAR(30) NOT NULL UNIQUE,
    company_name VARCHAR(255) NOT NULL,

    -- Exchange Codes
    nse_code VARCHAR(30),
    bse_code VARCHAR(30),

    -- Classification
    sector_id INTEGER REFERENCES sectors(sector_id),
    industry_id INTEGER REFERENCES industries(industry_id),

    macro_sector VARCHAR(255),
    sub_industry VARCHAR(255),

    -- Market Information
    market_cap NUMERIC(20,2),

    exchange VARCHAR(20) DEFAULT 'NSE',
    currency VARCHAR(10) DEFAULT 'INR',

    -- Company Details
    website TEXT,
    company_description TEXT,

    -- Data Source
    data_provider_id INTEGER REFERENCES data_providers(provider_id),

    -- Audit
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);