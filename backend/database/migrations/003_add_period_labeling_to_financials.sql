-- ============================================================
-- DynamiVest
-- Migration: 003_add_period_labeling_to_financials
--
-- Purpose:
--     Add period labeling columns (period_type, fiscal_year,
--     fiscal_quarter, period_label) to financial statement tables
--     and update unique constraints to support quarterly data.
-- ============================================================

-- 1. INCOME STATEMENT
ALTER TABLE income_statement
    ADD COLUMN IF NOT EXISTS period_type VARCHAR(20) NOT NULL DEFAULT 'annual',
    ADD COLUMN IF NOT EXISTS fiscal_year INTEGER,
    ADD COLUMN IF NOT EXISTS fiscal_quarter VARCHAR(10),
    ADD COLUMN IF NOT EXISTS period_label VARCHAR(40);

ALTER TABLE income_statement
    DROP CONSTRAINT IF EXISTS uq_income_statement_company_period;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_income_statement_company_period_type'
    ) THEN
        ALTER TABLE income_statement
            ADD CONSTRAINT uq_income_statement_company_period_type
            UNIQUE (company_id, period_type, period_end);
    END IF;
END $$;


-- 2. BALANCE SHEET
ALTER TABLE balance_sheet
    ADD COLUMN IF NOT EXISTS period_type VARCHAR(20) NOT NULL DEFAULT 'annual',
    ADD COLUMN IF NOT EXISTS fiscal_year INTEGER,
    ADD COLUMN IF NOT EXISTS fiscal_quarter VARCHAR(10),
    ADD COLUMN IF NOT EXISTS period_label VARCHAR(40);

ALTER TABLE balance_sheet
    DROP CONSTRAINT IF EXISTS uq_balance_sheet_company_period;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_balance_sheet_company_period_type'
    ) THEN
        ALTER TABLE balance_sheet
            ADD CONSTRAINT uq_balance_sheet_company_period_type
            UNIQUE (company_id, period_type, period_end);
    END IF;
END $$;


-- 3. CASH FLOW STATEMENT
ALTER TABLE cash_flow_statement
    ADD COLUMN IF NOT EXISTS period_type VARCHAR(20) NOT NULL DEFAULT 'annual',
    ADD COLUMN IF NOT EXISTS fiscal_year INTEGER,
    ADD COLUMN IF NOT EXISTS fiscal_quarter VARCHAR(10),
    ADD COLUMN IF NOT EXISTS period_label VARCHAR(40);

ALTER TABLE cash_flow_statement
    DROP CONSTRAINT IF EXISTS uq_cash_flow_company_period;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_cash_flow_company_period_type'
    ) THEN
        ALTER TABLE cash_flow_statement
            ADD CONSTRAINT uq_cash_flow_company_period_type
            UNIQUE (company_id, period_type, period_end);
    END IF;
END $$;


-- 4. BACKFILL EXISTING ANNUAL DATA
UPDATE income_statement
SET
    fiscal_year = EXTRACT(YEAR FROM period_end)::INTEGER,
    fiscal_quarter = 'FY',
    period_label = 'FY ' || (EXTRACT(YEAR FROM period_end)::INTEGER - 1)::TEXT || '-' || LPAD((EXTRACT(YEAR FROM period_end)::INTEGER % 100)::TEXT, 2, '0') || ' Annual'
WHERE period_label IS NULL;

UPDATE balance_sheet
SET
    fiscal_year = EXTRACT(YEAR FROM period_end)::INTEGER,
    fiscal_quarter = 'FY',
    period_label = 'FY ' || (EXTRACT(YEAR FROM period_end)::INTEGER - 1)::TEXT || '-' || LPAD((EXTRACT(YEAR FROM period_end)::INTEGER % 100)::TEXT, 2, '0') || ' Annual'
WHERE period_label IS NULL;

UPDATE cash_flow_statement
SET
    fiscal_year = EXTRACT(YEAR FROM period_end)::INTEGER,
    fiscal_quarter = 'FY',
    period_label = 'FY ' || (EXTRACT(YEAR FROM period_end)::INTEGER - 1)::TEXT || '-' || LPAD((EXTRACT(YEAR FROM period_end)::INTEGER % 100)::TEXT, 2, '0') || ' Annual'
WHERE period_label IS NULL;


-- 5. INDEXES FOR FAST FILTERING BY PERIOD TYPE & QUARTER
CREATE INDEX IF NOT EXISTS idx_income_statement_period_type
    ON income_statement(period_type);

CREATE INDEX IF NOT EXISTS idx_income_statement_fiscal_year_quarter
    ON income_statement(company_id, fiscal_year, fiscal_quarter);

CREATE INDEX IF NOT EXISTS idx_balance_sheet_period_type
    ON balance_sheet(period_type);

CREATE INDEX IF NOT EXISTS idx_cash_flow_period_type
    ON cash_flow_statement(period_type);
