CREATE TABLE industries (
    industry_id BIGSERIAL PRIMARY KEY,

    sector_id BIGINT NOT NULL,

    industry_name VARCHAR(100) NOT NULL,
    industry_code VARCHAR(30) UNIQUE,

    description TEXT,

    data_provider_id BIGINT NOT NULL,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);