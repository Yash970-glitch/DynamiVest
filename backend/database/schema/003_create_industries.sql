CREATE TABLE industries (
    industry_id SERIAL PRIMARY KEY,

    sector_id INTEGER REFERENCES sectors(sector_id),

    industry_name VARCHAR(255) NOT NULL,

    data_provider_id INTEGER REFERENCES data_providers(provider_id),

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE (sector_id, industry_name)
);