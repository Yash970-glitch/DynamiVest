-- ============================================================================
-- Migration: 012_create_orchestration_runs.sql
-- Description: Creates persistent table for tracking multi-agent workflow
--              orchestration runs, parameters, statuses, and performance timings.
-- ============================================================================

CREATE TABLE IF NOT EXISTS orchestration_runs (
    run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workflow_type VARCHAR(50) NOT NULL,                 -- 'COMPANY_ANALYSIS', 'PORTFOLIO_CONSTRUCTION', 'PORTFOLIO_EVALUATION', 'PORTFOLIO_REBALANCE'
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',      -- 'PENDING', 'RUNNING', 'COMPLETED', 'PARTIAL_SUCCESS', 'FAILED'
    as_of_date DATE,
    entity_id VARCHAR(50),                              -- Optional ticker or portfolio identifier
    parameters JSONB NOT NULL DEFAULT '{}'::jsonb,
    results JSONB,
    execution_lineage JSONB NOT NULL DEFAULT '[]'::jsonb, -- Sequence of agent steps, timings, cache hits/misses
    error_message TEXT,
    started_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP WITH TIME ZONE,
    duration_seconds NUMERIC(8, 3),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_orchestration_runs_status 
ON orchestration_runs (status, workflow_type, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_orchestration_runs_entity 
ON orchestration_runs (entity_id, created_at DESC);
