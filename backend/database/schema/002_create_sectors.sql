CREATE TABLE sectors (
    sector_id SERIAL PRIMARY KEY,

    sector_name VARCHAR(255) NOT NULL UNIQUE,

    data_provider_id INTEGER REFERENCES data_providers(provider_id),

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);