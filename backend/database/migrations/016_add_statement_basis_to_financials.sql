-- ============================================================
-- DynamiVest
-- Migration: 016_add_statement_basis_to_financials
--
-- Purpose:
--     Store consolidated statements alongside standalone ones.
--     Adds statement_basis ('standalone' | 'consolidated') to the
--     three financial statement tables and widens the unique
--     constraints to include it. Existing rows are standalone.
-- ============================================================

-- 1. INCOME STATEMENT
ALTER TABLE income_statement
    ADD COLUMN IF NOT EXISTS statement_basis VARCHAR(20) NOT NULL DEFAULT 'standalone';

ALTER TABLE income_statement
    DROP CONSTRAINT IF EXISTS uq_income_statement_company_period_type;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_income_statement_company_basis_period'
    ) THEN
        ALTER TABLE income_statement
            ADD CONSTRAINT uq_income_statement_company_basis_period
            UNIQUE (company_id, statement_basis, period_type, period_end);
    END IF;
END $$;


-- 2. BALANCE SHEET
ALTER TABLE balance_sheet
    ADD COLUMN IF NOT EXISTS statement_basis VARCHAR(20) NOT NULL DEFAULT 'standalone';

ALTER TABLE balance_sheet
    DROP CONSTRAINT IF EXISTS uq_balance_sheet_company_period_type;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_balance_sheet_company_basis_period'
    ) THEN
        ALTER TABLE balance_sheet
            ADD CONSTRAINT uq_balance_sheet_company_basis_period
            UNIQUE (company_id, statement_basis, period_type, period_end);
    END IF;
END $$;


-- 3. CASH FLOW STATEMENT
ALTER TABLE cash_flow_statement
    ADD COLUMN IF NOT EXISTS statement_basis VARCHAR(20) NOT NULL DEFAULT 'standalone';

ALTER TABLE cash_flow_statement
    DROP CONSTRAINT IF EXISTS uq_cash_flow_company_period_type;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_cash_flow_company_basis_period'
    ) THEN
        ALTER TABLE cash_flow_statement
            ADD CONSTRAINT uq_cash_flow_company_basis_period
            UNIQUE (company_id, statement_basis, period_type, period_end);
    END IF;
END $$;
