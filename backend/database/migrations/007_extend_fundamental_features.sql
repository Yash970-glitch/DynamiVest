-- ============================================================
-- DynamiVest
-- Migration: 007_extend_fundamental_features
--
-- Purpose:
--     Extend Fundamental Feature Store with missing high-value
--     financial ratios (ROIC, Quick Ratio, Cash Ratio, Debt/Assets,
--     Cash Conversion Cycle, FCF Margin, and Point-in-Time Valuation Multiples).
-- ============================================================

ALTER TABLE fundamental_features
    ADD COLUMN IF NOT EXISTS roic NUMERIC(12,6),
    ADD COLUMN IF NOT EXISTS quick_ratio NUMERIC(12,6),
    ADD COLUMN IF NOT EXISTS cash_ratio NUMERIC(12,6),
    ADD COLUMN IF NOT EXISTS debt_to_assets NUMERIC(12,6),
    ADD COLUMN IF NOT EXISTS cash_conversion_cycle NUMERIC(12,2),
    ADD COLUMN IF NOT EXISTS fcf_margin NUMERIC(12,6),
    ADD COLUMN IF NOT EXISTS pe_ratio NUMERIC(12,6),
    ADD COLUMN IF NOT EXISTS pb_ratio NUMERIC(12,6),
    ADD COLUMN IF NOT EXISTS ps_ratio NUMERIC(12,6),
    ADD COLUMN IF NOT EXISTS ev_to_ebitda NUMERIC(12,6),
    ADD COLUMN IF NOT EXISTS ev_to_ebit NUMERIC(12,6),
    ADD COLUMN IF NOT EXISTS ev_to_sales NUMERIC(12,6),
    ADD COLUMN IF NOT EXISTS earnings_yield NUMERIC(12,6),
    ADD COLUMN IF NOT EXISTS fcf_yield NUMERIC(12,6),
    ADD COLUMN IF NOT EXISTS dividend_yield NUMERIC(12,6),
    ADD COLUMN IF NOT EXISTS dividend_payout_ratio NUMERIC(12,6),
    ADD COLUMN IF NOT EXISTS peg_ratio NUMERIC(12,6);
