-- ============================================================================
-- Migration: 009_create_news_intelligence_tables.sql
-- Description: Creates tables for News Intelligence: API Quota Management,
--              Cached Raw/Normalized News Articles, and Clustered News Events.
-- ============================================================================

-- 1. Daily API Usage & Quota Tracker
CREATE TABLE IF NOT EXISTS news_api_usage (
    usage_id SERIAL PRIMARY KEY,
    provider_name VARCHAR(50) NOT NULL DEFAULT 'Marketaux',
    usage_date DATE NOT NULL,
    calls_used INT NOT NULL DEFAULT 0,
    max_daily_calls INT NOT NULL DEFAULT 100,
    last_request_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_news_api_usage UNIQUE (provider_name, usage_date)
);

CREATE INDEX IF NOT EXISTS idx_news_api_usage_date ON news_api_usage (provider_name, usage_date);

-- 2. News Articles & Query Cache
CREATE TABLE IF NOT EXISTS news_articles (
    article_id BIGSERIAL PRIMARY KEY,
    external_uuid VARCHAR(100) UNIQUE NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    snippet TEXT,
    url TEXT,
    source_name VARCHAR(150),
    published_at TIMESTAMP WITH TIME ZONE NOT NULL,
    language VARCHAR(10) DEFAULT 'en',
    query_type VARCHAR(50) NOT NULL DEFAULT 'general', -- 'company', 'market', 'macro', 'sector'
    query_key VARCHAR(100) NOT NULL,                    -- e.g. 'TCS.NS', 'CRUDE_OIL', 'NIFTY'
    raw_payload JSONB,
    expires_at TIMESTAMP WITH TIME ZONE,                -- Adaptive Cache TTL
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_news_articles_query ON news_articles (query_key, published_at DESC);
CREATE INDEX IF NOT EXISTS idx_news_articles_published ON news_articles (published_at DESC);
CREATE INDEX IF NOT EXISTS idx_news_articles_expires ON news_articles (expires_at);

-- 3. Clustered News Events & Catalyst Tracking
CREATE TABLE IF NOT EXISTS news_events (
    event_id BIGSERIAL PRIMARY KEY,
    article_id BIGINT REFERENCES news_articles(article_id) ON DELETE CASCADE,
    company_id BIGINT REFERENCES companies(company_id) ON DELETE SET NULL,
    sector_id BIGINT REFERENCES sectors(sector_id) ON DELETE SET NULL,
    symbol VARCHAR(50),
    event_category VARCHAR(50) NOT NULL,                -- 'Corporate', 'Macro', 'Sector', 'Market'
    catalyst_type VARCHAR(50) NOT NULL,                 -- 'earnings_beat', 'order_win', 'regulatory_action', 'crude_shock', etc.
    headline TEXT NOT NULL,
    entity_sentiment_score NUMERIC(5, 4),               -- -1.0000 to +1.0000
    importance_score INT DEFAULT 50,                    -- 0 to 100
    expected_impact VARCHAR(20) DEFAULT 'Neutral',      -- 'Positive', 'Negative', 'Neutral', 'Volatile'
    expected_horizon VARCHAR(20) DEFAULT '1-4W',        -- '1-5D', '1-4W', '1-3M'
    observed_return_1d NUMERIC(6, 4),                   -- Actual return +1D from price_history
    observed_return_5d NUMERIC(6, 4),                   -- Actual return +5D from price_history
    observed_return_20d NUMERIC(6, 4),                  -- Actual return +20D from price_history
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_news_events_symbol ON news_events (symbol, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_news_events_category ON news_events (event_category, catalyst_type);
CREATE INDEX IF NOT EXISTS idx_news_events_company ON news_events (company_id);
