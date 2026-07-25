CREATE TABLE companies (
    company_id BIGSERIAL PRIMARY KEY,

    symbol VARCHAR(20) NOT NULL UNIQUE,
    isin VARCHAR(20) NOT NULL UNIQUE,

    company_name VARCHAR(255) NOT NULL,
    short_name VARCHAR(100) NOT NULL,

    sector_id BIGINT NOT NULL,
    industry_id BIGINT NOT NULL,

    exchange VARCHAR(10) NOT NULL,

    listing_date DATE,

    face_value NUMERIC(10,2),

    currency VARCHAR(10) NOT NULL DEFAULT 'INR',

    website VARCHAR(255),

    company_description TEXT,

    data_provider_id BIGINT NOT NULL,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);