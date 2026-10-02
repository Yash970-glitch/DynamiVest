-- Migration: 008_technical_forecast_evaluations.sql
-- Creates table to persist technical forecasts, track real-world performance,
-- and power automated self-learning, calibration, and backtesting.

CREATE TABLE IF NOT EXISTS technical_forecast_evaluations (
    evaluation_id BIGSERIAL PRIMARY KEY,
    company_id INT NOT NULL REFERENCES companies(company_id) ON DELETE CASCADE,
    symbol VARCHAR(50) NOT NULL,
    timeframe VARCHAR(20) NOT NULL DEFAULT '1d',
    forecast_date DATE NOT NULL,
    horizon_days INT NOT NULL DEFAULT 21,
    
    -- Forecasted Properties
    base_price NUMERIC(15, 4) NOT NULL,
    predicted_terminal_price NUMERIC(15, 4) NOT NULL,
    predicted_return_pct NUMERIC(10, 4) NOT NULL,
    lower_bound_10th NUMERIC(15, 4) NOT NULL,
    upper_bound_90th NUMERIC(15, 4) NOT NULL,
    uncertainty_score NUMERIC(6, 4) NOT NULL,
    technical_bias VARCHAR(50) NOT NULL,
    pattern_prob_up NUMERIC(6, 4),
    pattern_expected_return NUMERIC(10, 4),
    predicted_path JSONB,
    
    -- Realized Outcomes (Evaluated once horizon passes)
    realized_date DATE,
    realized_terminal_price NUMERIC(15, 4),
    realized_return_pct NUMERIC(10, 4),
    realized_path JSONB,
    
    -- Performance & Accuracy Metrics
    directional_correct BOOLEAN,
    path_mae NUMERIC(15, 4),
    path_rmse NUMERIC(15, 4),
    path_mape_pct NUMERIC(10, 4),
    interval_covered BOOLEAN,
    simulated_pnl_pct NUMERIC(10, 4),
    
    -- Lifecycle
    evaluation_status VARCHAR(30) NOT NULL DEFAULT 'pending', -- 'pending', 'evaluated', 'expired'
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    evaluated_at TIMESTAMP,
    
    CONSTRAINT uq_tech_forecast UNIQUE (company_id, forecast_date, horizon_days, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_tech_eval_company_date ON technical_forecast_evaluations (company_id, forecast_date);
CREATE INDEX IF NOT EXISTS idx_tech_eval_status ON technical_forecast_evaluations (evaluation_status);
CREATE INDEX IF NOT EXISTS idx_tech_eval_symbol ON technical_forecast_evaluations (symbol);
