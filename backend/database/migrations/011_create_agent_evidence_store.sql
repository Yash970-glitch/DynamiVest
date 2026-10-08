-- ============================================================================
-- Migration: 011_create_agent_evidence_store.sql
-- Description: Creates persistent Agent Output & Evidence Store tables,
--              access-optimized latest analysis view, and data request store.
-- ============================================================================

-- 1. Persistent Agent Output & Evidence Store
CREATE TABLE IF NOT EXISTS agent_analyses (
    analysis_id BIGSERIAL PRIMARY KEY,
    entity_type VARCHAR(20) NOT NULL DEFAULT 'COMPANY',  -- 'COMPANY', 'MARKET', 'SECTOR', 'MACRO'
    entity_id VARCHAR(50) NOT NULL,                     -- e.g. 'RELIANCE', 'TCS', 'NIFTY50', 'IT'
    company_id BIGINT REFERENCES companies(company_id) ON DELETE SET NULL,
    agent_type VARCHAR(30) NOT NULL,                     -- 'FUNDAMENTAL', 'TECHNICAL', 'NEWS', 'MARKET_INTELLIGENCE'
    agent_version VARCHAR(20) NOT NULL DEFAULT '1.0',
    analysis_timestamp TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    data_as_of DATE NOT NULL,
    input_lineage JSONB NOT NULL DEFAULT '{}'::jsonb,    -- data versions, price dates, feature versions
    structured_output JSONB NOT NULL,                    -- machine-readable analytical snapshot
    confidence_score NUMERIC(5, 4),                      -- 0.0000 to 1.0000
    status VARCHAR(20) NOT NULL DEFAULT 'COMPLETED',     -- 'COMPLETED', 'PARTIAL', 'FAILED'
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Fast lookup index for latest analysis by entity and agent type
CREATE INDEX IF NOT EXISTS idx_agent_analyses_lookup 
ON agent_analyses (entity_type, entity_id, agent_type, analysis_timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_agent_analyses_company 
ON agent_analyses (company_id, agent_type, analysis_timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_agent_analyses_timestamp 
ON agent_analyses (analysis_timestamp DESC);

-- 2. Access-Optimized View: Latest Valid Analysis per Entity & Agent Type
CREATE OR REPLACE VIEW latest_agent_analyses AS
SELECT DISTINCT ON (entity_type, entity_id, agent_type)
    analysis_id,
    entity_type,
    entity_id,
    company_id,
    agent_type,
    agent_version,
    analysis_timestamp,
    data_as_of,
    confidence_score,
    structured_output,
    input_lineage,
    created_at
FROM agent_analyses
WHERE status = 'COMPLETED'
ORDER BY entity_type, entity_id, agent_type, analysis_timestamp DESC;

-- 3. Data Requests & Deduplication Store
CREATE TABLE IF NOT EXISTS data_requests (
    request_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    requester_agents TEXT[] NOT NULL DEFAULT '{}',       -- ['TECHNICAL', 'FUNDAMENTAL', 'RISK_REWARD']
    entity_type VARCHAR(20) NOT NULL DEFAULT 'COMPANY',  -- 'COMPANY', 'INDEX', 'MACRO'
    entity_id VARCHAR(50) NOT NULL,                      -- 'RELIANCE', 'NIFTY50', '10Y_GSEC'
    dataset VARCHAR(50) NOT NULL,                        -- 'price_history', 'technical_features', etc.
    timeframe VARCHAR(10) NOT NULL DEFAULT '1D',
    start_date DATE,
    end_date DATE,
    priority VARCHAR(10) NOT NULL DEFAULT 'NORMAL',      -- 'LOW', 'NORMAL', 'HIGH', 'CRITICAL'
    reason TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',       -- 'PENDING', 'PROCESSING', 'COMPLETED', 'FAILED', 'CANCELLED'
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    error_message TEXT
);

CREATE INDEX IF NOT EXISTS idx_data_requests_status 
ON data_requests (status, entity_type, entity_id, dataset);

CREATE INDEX IF NOT EXISTS idx_data_requests_created 
ON data_requests (created_at DESC);
