
-- ============================================================
-- Dynamivest
-- Migration: 001_create_financial_statements
--
-- Purpose:
--     Create normalized financial statement tables.
--
-- Architecture:
--     companies
--         ├── balance_sheet
--         ├── income_statement
--         └── cash_flow_statement
--
-- Rules:
--     - Stores reported financial data only.
--     - No calculated financial metrics.
--     - No valuation metrics.
--     - Derived metrics belong to the Feature Store.
--     - One company + one period_end = one statement record.
-- ============================================================


-- ============================================================
-- 1. BALANCE SHEET
-- ============================================================

CREATE TABLE balance_sheet (

    balance_sheet_id BIGSERIAL PRIMARY KEY,

    company_id INTEGER NOT NULL
        REFERENCES companies(company_id),

    period_start DATE NOT NULL,
    period_end DATE NOT NULL,
    result_date DATE,

    -- Assets
    total_assets NUMERIC(20,2),
    current_assets NUMERIC(20,2),
    noncurrent_assets NUMERIC(20,2),

    cash_and_cash_equivalents NUMERIC(20,2),
    other_bank_balances NUMERIC(20,2),

    current_investments NUMERIC(20,2),
    noncurrent_investments NUMERIC(20,2),

    current_financial_assets NUMERIC(20,2),
    noncurrent_financial_assets NUMERIC(20,2),

    trade_receivables_current NUMERIC(20,2),
    trade_receivables_noncurrent NUMERIC(20,2),

    inventories NUMERIC(20,2),

    property_plant_equipment NUMERIC(20,2),
    capital_work_in_progress NUMERIC(20,2),

    intangible_assets NUMERIC(20,2),

    -- Liabilities
    total_liabilities NUMERIC(20,2),
    current_liabilities NUMERIC(20,2),
    noncurrent_liabilities NUMERIC(20,2),

    trade_payables_current NUMERIC(20,2),
    trade_payables_noncurrent NUMERIC(20,2),

    current_financial_liabilities NUMERIC(20,2),
    noncurrent_financial_liabilities NUMERIC(20,2),

    borrowings_current NUMERIC(20,2),
    borrowings_noncurrent NUMERIC(20,2),

    current_tax_liabilities NUMERIC(20,2),

    provisions_current NUMERIC(20,2),
    provisions_noncurrent NUMERIC(20,2),

    other_current_liabilities NUMERIC(20,2),
    other_noncurrent_liabilities NUMERIC(20,2),

    -- Equity
    total_equity NUMERIC(20,2),
    equity_capital NUMERIC(20,2),
    reserves NUMERIC(20,2),

    deferred_tax_assets_net NUMERIC(20,2),
    deferred_tax_liabilities_net NUMERIC(20,2),

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_balance_sheet_company_period
        UNIQUE (company_id, period_end)
);


-- ============================================================
-- 2. INCOME STATEMENT
-- ============================================================

CREATE TABLE income_statement (

    income_statement_id BIGSERIAL PRIMARY KEY,

    company_id INTEGER NOT NULL
        REFERENCES companies(company_id),

    period_start DATE NOT NULL,
    period_end DATE NOT NULL,
    result_date DATE,

    -- Revenue
    revenue_from_operations NUMERIC(20,2),
    other_revenue_from_operations NUMERIC(20,2),
    other_income NUMERIC(20,2),

    total_income NUMERIC(20,2),

    -- Expenses
    total_expenses NUMERIC(20,2),

    cost_of_materials_consumed NUMERIC(20,2),
    purchases_of_stock_in_trade NUMERIC(20,2),
    changes_in_inventories NUMERIC(20,2),

    employee_benefit_expense NUMERIC(20,2),
    depreciation_and_amortisation NUMERIC(20,2),

    finance_costs NUMERIC(20,2),
    other_expenses NUMERIC(20,2),

    -- Profit
    profit_before_tax NUMERIC(20,2),

    current_tax NUMERIC(20,2),
    deferred_tax NUMERIC(20,2),
    tax_expense NUMERIC(20,2),

    exceptional_items_before_tax NUMERIC(20,2),
    extraordinary_items NUMERIC(20,2),

    -- EPS / Shares
    diluted_outstanding_shares NUMERIC(20,4),
    eps NUMERIC(20,4),

    -- OCI
    other_comprehensive_income_net_of_taxes NUMERIC(20,2),

    non_controlling_interests NUMERIC(20,2),

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_income_statement_company_period
        UNIQUE (company_id, period_end)
);


-- ============================================================
-- 3. CASH FLOW STATEMENT
-- ============================================================

CREATE TABLE cash_flow_statement (

    cash_flow_id BIGSERIAL PRIMARY KEY,

    company_id INTEGER NOT NULL
        REFERENCES companies(company_id),

    period_start DATE NOT NULL,
    period_end DATE NOT NULL,
    result_date DATE,

    -- Operating Activities
    cash_flows_from_operating_activities NUMERIC(20,2),

    adjustments_for_working_capital_change NUMERIC(20,2),

    income_taxes_paid_operating NUMERIC(20,2),
    interest_paid_operating NUMERIC(20,2),
    interest_received_operating NUMERIC(20,2),

    -- Investing Activities
    cash_flows_from_investing_activities NUMERIC(20,2),

    purchase_of_ppe NUMERIC(20,2),
    purchase_of_intangible_assets NUMERIC(20,2),
    purchase_of_fixed_intangible_assets NUMERIC(20,2),

    sale_of_fixed_intangible_assets NUMERIC(20,2),

    dividends_received_investing NUMERIC(20,2),
    interest_received_investing NUMERIC(20,2),

    obtaining_control_of_subsidiaries NUMERIC(20,2),
    losing_control_of_subsidiaries NUMERIC(20,2),

    other_investing_cash_flows NUMERIC(20,2),

    -- Financing Activities
    cash_flows_from_financing_activities NUMERIC(20,2),

    dividends_paid_financing NUMERIC(20,2),

    repayments_of_borrowings NUMERIC(20,2),
    proceeds_from_borrowings NUMERIC(20,2),

    -- Final Cash Movement
    foreign_exchange_effects NUMERIC(20,2),
    net_cash_flow NUMERIC(20,2),

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_cash_flow_company_period
        UNIQUE (company_id, period_end)
);


-- ============================================================
-- INDEXES
-- ============================================================

CREATE INDEX idx_balance_sheet_company_id
    ON balance_sheet(company_id);

CREATE INDEX idx_balance_sheet_period_end
    ON balance_sheet(period_end);


CREATE INDEX idx_income_statement_company_id
    ON income_statement(company_id);

CREATE INDEX idx_income_statement_period_end
    ON income_statement(period_end);


CREATE INDEX idx_cash_flow_company_id
    ON cash_flow_statement(company_id);

CREATE INDEX idx_cash_flow_period_end
    ON cash_flow_statement(period_end);


-- ============================================================
-- MIGRATION COMPLETE
-- ============================================================