-- ============================================================
-- DynamiVest
-- Migration: 017_create_preferred_statement_views
--
-- Purpose:
--     Analysis reads one statement per company and period.
--     These views pick the consolidated statement where the
--     company filed one for that period, and the standalone
--     statement otherwise.
-- ============================================================

CREATE OR REPLACE VIEW income_statement_preferred AS
SELECT DISTINCT ON (company_id, period_type, period_end) *
FROM income_statement
ORDER BY company_id, period_type, period_end, (statement_basis = 'consolidated') DESC;

CREATE OR REPLACE VIEW balance_sheet_preferred AS
SELECT DISTINCT ON (company_id, period_type, period_end) *
FROM balance_sheet
ORDER BY company_id, period_type, period_end, (statement_basis = 'consolidated') DESC;

CREATE OR REPLACE VIEW cash_flow_statement_preferred AS
SELECT DISTINCT ON (company_id, period_type, period_end) *
FROM cash_flow_statement
ORDER BY company_id, period_type, period_end, (statement_basis = 'consolidated') DESC;
