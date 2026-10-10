# DynamiVest Database Schema Documentation

This document describes all database tables in the DynamiVest system, their purposes, key columns, and relationships.

---

## 1. Core Reference Tables

### companies
Master table containing permanent company metadata. Every asset in the system links back to this table using `company_id`.

* **Primary Key**: `company_id` (SERIAL)
* **Columns**:
  * `symbol`: Unique internal ticker symbol (e.g., `TCS`, `RELIANCE`, `ITC`).
  * `company_name`: Official legal company name.
  * `nse_code`: Trading symbol on the National Stock Exchange of India.
  * `bse_code`: Trading code on the Bombay Stock Exchange.
  * `sector_id`: Foreign key referencing `sectors.sector_id`.
  * `industry_id`: Foreign key referencing `industries.industry_id`.
  * `macro_sector`: High-level economic sector (e.g., Information Technology, Financials).
  * `sub_industry`: Detailed business classification.
  * `market_cap`: Market capitalization in INR Crores.
  * `exchange`: Primary trading exchange (`NSE` or `BSE`).
  * `currency`: Currency code (default `INR`).
  * `website`: Official company website URL.
  * `company_description`: Business overview.
  * `data_provider_id`: Foreign key referencing `data_providers.provider_id`.
  * `created_at` / `updated_at`: Timestamps.

### sectors
Standardized classification of broad market sectors.

* **Primary Key**: `sector_id` (SERIAL)
* **Columns**:
  * `sector_name`: Name of the sector (e.g., FMCG, Energy, Technology).
  * `created_at`: Timestamp.

### industries
Granular classification of business lines within sectors.

* **Primary Key**: `industry_id` (SERIAL)
* **Columns**:
  * `sector_id`: Foreign key referencing `sectors.sector_id`.
  * `industry_name`: Name of the industry (e.g., IT Consulting, Private Banks).
  * `created_at`: Timestamp.

### data_providers
Registry of upstream market data sources.

* **Primary Key**: `provider_id` (SERIAL)
* **Columns**:
  * `provider_name`: Source name (e.g., `YAHOO_FINANCE`, `FINEDGE`, `RBI`, `MARKETAUX`).
  * `is_active`: Boolean flag indicating if ingestion from this source is active.
  * `created_at`: Timestamp.

---

## 2. Market and Historical Price Tables

### price_history
Stores historical open, high, low, close, and volume (OHLCV) price candles for individual securities.

* **Primary Key**: `price_id` (SERIAL)
* **Key Columns**:
  * `company_id`: Foreign key referencing `companies.company_id`.
  * `candle_datetime`: Timestamp of the price observation.
  * `timeframe`: Bar duration (e.g., `1d`, `4h`, `1h`).
  * `open_price`, `high_price`, `low_price`, `close_price`: Numeric price values.
  * `volume`: Number of shares traded.
  * `data_provider_id`: Foreign key referencing `data_providers.provider_id`.
* **Constraint**: Unique on `(company_id, candle_datetime, timeframe)`.

### market_indexes
Registry of market benchmarks and sectoral indices.

* **Primary Key**: `index_id` (SERIAL)
* **Columns**:
  * `symbol`: Unique index symbol (e.g., `^NSEI` for NIFTY 50, `^NSEBANK` for NIFTY Bank).
  * `index_name`: Full descriptive name.
  * `exchange`: Exchange code.

### index_constituents
Tracks which companies belong to which market index, including index weighting.

* **Columns**:
  * `index_id`: Foreign key referencing `market_indexes.index_id`.
  * `company_id`: Foreign key referencing `companies.company_id`.
  * `weight`: Percentage weight of the stock within the index.
  * `effective_date`: Date when the constituent weight became active.

### index_price_history
Stores historical benchmark daily and intraday prices for market indices.

* **Columns**:
  * `index_id`: Foreign key referencing `market_indexes.index_id`.
  * `candle_datetime`: Timestamp.
  * `open_price`, `high_price`, `low_price`, `close_price`, `volume`.

### risk_free_rates
Daily sovereign risk-free yield curve benchmarks (e.g., RBI 91-day Treasury Bills, 10-year G-Sec).

* **Columns**:
  * `rate_date`: Observation date.
  * `tenor`: Rate tenor (e.g., `91D`, `364D`, `10Y`).
  * `annualized_rate`: Annual risk-free rate percentage (e.g., 6.50%).
  * `provider_id`: Foreign key referencing `data_providers.provider_id`.

---

## 3. Fundamental Financial Statements

### balance_sheet
Annual and quarterly balance sheet filings for companies.

* **Columns**:
  * `company_id`: Foreign key referencing `companies.company_id`.
  * `filing_date`: As-of date of the financial statement.
  * `period_type`: Period duration (`ANNUAL` or `QUARTERLY`).
  * `total_assets`, `current_assets`, `cash_and_equivalents`.
  * `total_liabilities`, `current_liabilities`, `short_term_debt`, `long_term_debt`.
  * `total_equity`, `retained_earnings`.

### income_statement
Profit and loss statements across historical fiscal periods.

* **Columns**:
  * `company_id`: Foreign key referencing `companies.company_id`.
  * `filing_date`: Fiscal period closing date.
  * `period_type`: `ANNUAL` or `QUARTERLY`.
  * `revenue`: Net sales / top-line revenue.
  * `ebitda`, `ebit`, `operating_income`.
  * `interest_expense`, `tax_expense`.
  * `net_income`, `diluted_eps`.

### cash_flow
Statement of cash flows detailing operating, investing, and financing cash generation.

* **Columns**:
  * `company_id`: Foreign key referencing `companies.company_id`.
  * `filing_date`: Fiscal period closing date.
  * `period_type`: `ANNUAL` or `QUARTERLY`.
  * `operating_cash_flow`: Cash generated from core operations.
  * `capital_expenditures`: Investments in plant, property, and equipment (CapEx).
  * `free_cash_flow`: Operating cash flow minus CapEx.
  * `investing_cash_flow`: Net cash from investing activities.
  * `financing_cash_flow`: Net cash from debt and equity financing.

---

## 4. Feature Store Tables

### technical_features
Pre-computed technical indicators across multiple historical dates and timeframes.

* **Columns**:
  * `company_id`: Foreign key referencing `companies.company_id`.
  * `feature_date`: Calculation date.
  * `timeframe`: Observation interval (`1d`, `4h`).
  * `rsi_14`: Relative Strength Index (14 periods).
  * `macd_line`, `macd_signal`, `macd_histogram`: MACD oscillator values.
  * `sma_20`, `sma_50`, `sma_200`, `ema_20`: Trend moving averages.
  * `bollinger_upper`, `bollinger_middle`, `bollinger_lower`: Volatility bands.
  * `atr_14`: Average True Range.
  * `adx_14`: Trend strength index.

### fundamental_features
Normalized financial ratios and valuation metrics.

* **Columns**:
  * `company_id`: Foreign key referencing `companies.company_id`.
  * `feature_date`: Calculation date.
  * `pe_ratio`, `pb_ratio`, `ev_to_ebitda`: Valuation multiples.
  * `roe`, `roa`, `roce`: Profitability ratios.
  * `debt_to_equity`, `interest_coverage`: Solvency ratios.
  * `current_ratio`, `quick_ratio`: Liquidity metrics.
  * `fcf_yield`: Free cash flow yield.
  * `piotroski_f_score`, `altman_z_score`: Financial stability scores.

### market_features
System-wide and sector-wide market regime indicators.

* **Columns**:
  * `feature_date`: Date of the observation.
  * `india_vix`: Realized and implied market volatility index.
  * `market_breadth_advance_decline`: Ratio of advancing to declining stocks.
  * `nifty_trend_state`: Current regime classification (`BULLISH`, `BEARISH`, `CONSOLIDATING`, `TURBULENT`).
  * `sector_rotation_quadrant`: Leading, Weakening, Lagging, or Improving sector states.

---

## 5. News and Intelligence Tables

### news_articles
Stores ingested financial news articles, announcements, and press releases.

* **Primary Key**: `article_id` (SERIAL)
* **Columns**:
  * `title`: Headline text.
  * `content`: Article body or summary.
  * `published_at`: Publication timestamp.
  * `source_name`: News outlet or data provider.
  * `sentiment_score`: Inferred polarity score (-1.0 to +1.0).

### news_catalysts
Discrete market events extracted from news articles with estimated economic half-life.

* **Columns**:
  * `article_id`: Foreign key referencing `news_articles.article_id`.
  * `catalyst_type`: Classification (e.g., `EARNINGS_BEAT`, `REGULATORY_FINE`, `MANAGEMENT_CHANGE`).
  * `catalyst_direction`: Expected impact (`POSITIVE`, `NEGATIVE`, `NEUTRAL`).
  * `confidence_score`: Extraction confidence (0.0 to 1.0).
  * `estimated_duration_days`: Estimated duration of price impact.

### news_entity_impacts
Links extracted catalysts to specific companies and estimated price shocks.

* **Columns**:
  * `catalyst_id`: Foreign key referencing `news_catalysts.catalyst_id`.
  * `company_id`: Foreign key referencing `companies.company_id`.
  * `impact_magnitude`: Estimated percentage price impact.
  * `relevance_score`: Relevance of the news story to this specific ticker.

---

## 6. Multi-Agent Coordination and Audit Tables

### agent_evidence_store
Shared blackboard database storing formal point-in-time analysis snapshots generated by specialist agents.

* **Primary Key**: `snapshot_id` (SERIAL)
* **Columns**:
  * `agent_name`: Name of the agent (`FUNDAMENTAL`, `TECHNICAL`, `NEWS`, `MARKET_INTELLIGENCE`, `RISK_REWARD`).
  * `symbol`: Asset ticker symbol or `MARKET` for macro evidence.
  * `as_of_date`: Valid observation date of the analysis (prevents look-ahead bias).
  * `evidence_json`: Complete structured JSON payload produced by the agent.
  * `created_at`: Wall-clock persistence timestamp.

### agent_data_requests
Coordinates async data requests between agents, eliminating duplicate fetching and enabling deduplication.

* **Primary Key**: `request_id` (UUID)
* **Columns**:
  * `requester_agent`: Agent requesting data.
  * `resource_key`: Unique string identifier for requested dataset (e.g., `TCS/price_history`).
  * `status`: Request status (`PENDING`, `FULFILLED`, `FAILED`).
  * `created_at` / `fulfilled_at`: Timestamps.

### orchestration_runs
Tracks persistent audit records for system-wide multi-agent workflow executions.

* **Primary Key**: `run_id` (UUID)
* **Columns**:
  * `workflow_type`: Workflow category (`COMPANY_ANALYSIS`, `PORTFOLIO_CONSTRUCTION`, `PORTFOLIO_EVALUATION`, `PORTFOLIO_REBALANCE`).
  * `status`: Current state (`PENDING`, `RUNNING`, `COMPLETED`, `PARTIAL_SUCCESS`, `FAILED`).
  * `as_of_date`: Evaluation date.
  * `entity_id`: Target ticker or portfolio identifier.
  * `parameters`: JSONB input arguments.
  * `results`: JSONB output report.
  * `execution_lineage`: JSONB array of agent steps, cache hits, and individual step timings.
  * `error_message`: Failure description if applicable.
  * `started_at` / `completed_at`: Execution timestamps.
  * `duration_seconds`: Total runtime in seconds.

---

## 7. Migration Management

Database migrations are tracked in `backend/database/migrations/` and managed using the `runner.py` script:

* `001_create_financial_statements.sql`
* `002_create_market_indexes.sql`
* `003_add_period_labeling_to_financials.sql`
* `004_create_technical_features.sql`
* `005_create_fundamental_features.sql`
* `006_create_market_features.sql`
* `007_extend_fundamental_features.sql`
* `008_technical_forecast_evaluations.sql`
* `009_create_news_intelligence_tables.sql`
* `010_create_risk_free_rates_table.sql`
* `011_create_agent_evidence_store.sql`
* `012_create_orchestration_runs.sql`