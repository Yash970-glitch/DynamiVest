CREATE TABLE data_providers (
    provider_id BIGSERIAL PRIMARY KEY,

    provider_name VARCHAR(100) NOT NULL UNIQUE,

    provider_type VARCHAR(50) NOT NULL,

    website VARCHAR(255),

    description TEXT,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);