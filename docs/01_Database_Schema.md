# DynamiVest Database Schema

This document explains the PostgreSQL tables and views used across DynamiVest (created by migrations `001` through `017` in `backend/database/migrations/`).

---

## 1. Core Company & Reference Tables
- **`companies`**: Master list of NSE/BSE stocks (`company_id`, `symbol`, `company_name`, `nse_code`, `bse_code`, `sector_id`, `industry_id`, `exchange`, `website`, `company_description`).
- **`sectors`** & **`industries`**: Standardized sector and industry groupings linked to companies.
- **`data_providers`**: Registry of external sources (`YAHOO_FINANCE`, `FINEDGE`, `RBI`, `MARKETAUX`, etc.).

---

## 2. Prices, Indices & Sovereign Rates
- **`price_history`**: Raw historical OHLCV candles (`company_id`, `candle_datetime`, `timeframe`, `open_price`, `high_price`, `low_price`, `close_price`, `volume`).
- **`price_history_clean`**, **`price_adjustment_factors`**, **`price_suspect_ranges`**: Split/bonus-adjusted daily price series used by all agents, charts, technical ML, and the screener (`scripts/run_price_quality.py`).
- **`market_indexes`**, **`index_constituents`**, **`index_price_history`**: Benchmark, sectoral, commodity, and FX indices (`NIF50`, `NIF500`, `INDVIX`, `NIFBAN`, `NIFIT`, `GOLD`, `SILVER`, `CRUDEOIL`, `COPPER`, `USDINR`) and their index members.
- **`risk_free_rates`**: Daily RBI sovereign yields (`yield_date`, `instrument`, `tenor`, `yield_percent`, `source`).

---

## 3. Financial Statements
- **`income_statement`**, **`balance_sheet`**, **`cash_flow_statement`**: Annual and quarterly corporate filings with `period_start`, `period_end`, `result_date`, and statement basis (`consolidated` / `standalone`).
- **`income_statement_preferred`**, **`balance_sheet_preferred`**, **`cash_flow_statement_preferred`**: Database views (migration `017`) that pick one preferred filing per company and period so consolidated/standalone duplicates don't double-count.

---

## 4. Feature Stores
- **`technical_features`**: Precomputed daily indicators (`price_vs_ema20/50/200`, `return_5d/20d/60d`, `rsi_14`, `macd_histogram`, `atr_pct`, `volatility_20d`, `drawdown_252d`, `volume_ratio_20d`).
- **`fundamental_features`**: Precomputed ratios and growth rates (`roe`, `roce`, `roa`, `roic`, `ebitda_margin`, `pat_margin`, `revenue_yoy_growth`, `pat_yoy_growth`, `debt_to_equity`, `interest_coverage`, `current_ratio`, `cfo_to_pat`, `fcf_yield`, `pe_ratio`, `pb_ratio`, `ev_to_ebitda`, `dividend_yield`, `cash_conversion_cycle`, etc.).
- **`market_index_features`** & **`market_breadth_features`**: Benchmark momentum/volatility and share of indices above EMA 50/200 or positive over 1D–126D.

---

## 5. Unified News & Event Study Tables
- **`news_items`**: Deduplicated headlines and exchange filings from NSE announcements, Economic Times, Moneycontrol, Google News, Marketaux, and GDELT (`source`, `title`, `url`, `published_at`, `cluster_id`).
- **`news_item_scores`**: Lexicon sentiment score (`sentiment`, `label`, `event_type`, `rationale`) per `news_id` and scoring method (`lexicon_v1`).
- **`news_item_companies`**: Links each news item to matching companies (`match_method`, `confidence`).
- **`news_event_returns`**: Precomputed market-model abnormal returns (`car_pre_5`, `car_0`, `car_0_1`, `car_0_5`, `car_0_20`) against `NIF500` for clustered company-news events.
- **`news_events`**, **`news_articles`**, **`news_api_usage`**, **`news_fetch_log`**: Structured catalyst events and provider fetch logs.

---

## 6. Agent Evidence, Audit & Evaluation Tables
- **`agent_analyses`**: Shared blackboard storing completed outputs (`structured_output` JSONB, `entity_type`, `entity_id`, `agent_type`, `data_as_of`, `analysis_timestamp`, `confidence_score`, `input_lineage`) for `FUNDAMENTAL`, `TECHNICAL`, `NEWS`, `MARKET_INTELLIGENCE`, `RISK_REWARD`, `PORTFOLIO_CONSTRUCTION`, `PORTFOLIO_EVALUATION`, `PORTFOLIO_REBALANCE`, and `EXPLAINER`.
- **`data_requests`**: Coordinates and deduplicates concurrent data fetches across agents.
- **`orchestration_runs`**: Audit trail of multi-agent workflow executions (`run_id`, `workflow_type`, `status`, timings, lineage).
- **`technical_forecast_evaluations`**: Historical forecast calibration records.
