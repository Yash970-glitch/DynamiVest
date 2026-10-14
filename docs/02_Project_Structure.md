# DynamiVest Project Structure Documentation

This document explains the organization of the DynamiVest repository, the responsibility of each folder, and where each major feature lives.

---

## High-Level Repository Layout

```
DynamiVest/
├── backend/                  # Core backend application code
│   ├── agents/               # Autonomous analysis and portfolio agents
│   ├── api/                  # FastAPI application, routers, and request/response schemas
│   ├── config/               # System configuration, paths, and constants
│   ├── database/             # Schema, migrations, connections, and seeds
│   ├── etl/                  # Extract, Transform, Load pipelines
│   ├── features/             # Feature stores (technical, fundamental, market)
│   ├── orchestrator/         # System-wide workflow coordinator and execution audit
│   └── providers/            # External data provider clients (APIs and scrapers)
├── docs/                     # Project architecture and technical documentation
├── scripts/                  # Command-line runners and verification scripts
├── tests/                    # Automated unit, integration, and regression tests
├── requirements.txt          # Python dependencies
└── README.md                 # Project introduction
```

---

## Detailed Directory Breakdown

### 1. `backend/agents/`
Contains the specialist intelligence agents and the portfolio management agent.

* **`common/`**: Shared infrastructure across all agents.
  * `evidence_store.py`: Persistence layer for structured point-in-time analysis snapshots (`agent_evidence_store`).
  * `data_request_manager.py`: Request coordination bus to deduplicate queries across agents.
  * `freshness_policy.py`: Enforces data freshness thresholds and guards against look-ahead bias.
  * `data_availability.py`: Inspects availability of historical data across dates.

* **`fundamental/`**: Evaluates corporate balance sheets, profitability, and accounting quality.
  * `agent.py`: Orchestrates fundamental analysis for a company.
  * `statement_analyzer.py`: Normalizes financial statements.
  * `scorecard.py`: Computes 5-pillar fundamental scores (Growth, Profitability, Solvency, Quality, Valuation).
  * `forensics.py`: Detects earnings manipulation (Beneish M-Score style forensics).
  * `cash_flow_bridge.py`: Reconciles net income to free cash flow generation.
  * `peer_benchmark.py`: Evaluates companies against peer groups.

* **`technical/`**: Analyzes market structure, price trends, and multi-timeframe price behavior.
  * `agent.py`: Main technical analysis orchestrator.
  * `deterministic.py`: Computes RSI, MACD, Moving Averages, Bollinger Bands, and ADX.
  * `baseline_forecaster.py`: GBM statistical baseline price forecaster (Kronos is not integrated).
  * `market_structure.py`: Identifies support/resistance levels and trend stages.
  * `evaluator.py`: Backtests and evaluates technical forecast accuracy.

* **`news/`**: Extracts and interprets news catalysts and sentiment.
  * `agent.py`: Main news intelligence agent.
  * `catalyst_engine.py`: Categorizes news catalysts and applies half-life decay models.
  * `event_study.py`: Evaluates historical price reactions following similar news events.
  * `entity_resolver.py`: Maps company names and tickers in news articles.

* **`market_sentiment/`**: Macro and market-wide intelligence.
  * `agent.py`: Aggregates market regime data.
  * `regime_engine.py`: Classifies broad market condition (Bullish, Bearish, Sideways, Turbulent).
  * `sector_rotation_engine.py`: Tracks business cycle sector rotations.
  * `cross_asset_engine.py`: Analyzes bond yields, currency moves, and commodity spillovers.

* **`risk_reward/`**: Synthesizes inputs from specialist agents into actionable risk and return metrics.
  * `agent.py`: Main risk-reward coordinator.
  * `risk_engine.py`: Computes volatility, systematic beta, downside deviation, VaR, and CVaR.
  * `return_engine.py`: Computes multi-factor expected return and expected alpha.
  * `synthesis_engine.py`: Combines risk and return into risk-reward classification and conviction ratings.

* **`portfolio/`**: Portfolio construction, client portfolio evaluation, and risk-driven rebalancing.
  * `agent.py`: Unified portfolio agent interface.
  * `construction_service.py`: Builds optimal allocations using constrained optimization.
  * `evaluation_engine.py`: Evaluates existing portfolios for CAGR, Sharpe, Sortino, VaR, and PCR risk attribution.
  * `optimization_engine.py`: SLSQP numerical solver with diversification and sector constraints.
  * `risk_monitor.py`: Detects meaningful risk increases between historical evaluation dates.
  * `rebalance_service.py`: Generates reconciled trade orders and routes de-risked capital into cash buffers.

---

### 2. `backend/database/`
Database connectivity, table definitions, and migrations.

* **`connection.py`**: Thread-safe PostgreSQL connection factory and context managers.
* **`migrations/`**: Sequenced SQL scripts (`001_...` to `011_...`) tracking schema evolution.
* **`migrations/runner.py`**: Automated migration runner that applies pending migrations in order.
* **`schema/`**: Baseline DDL files for core reference tables.
* **`seeds/`**: Initial reference data seed scripts (e.g., seeding data providers).

---

### 3. `backend/etl/`
Data ingestion pipelines that extract raw financial data, transform it into standard formats, and load it into PostgreSQL.

* **`extract.py`**: Extraction wrappers.
* **`transform.py`**: Cleans and validates incoming numbers, dates, and symbols.
* **`loaders/`**: Dedicated loader modules for companies, financial statements, historical prices, and index data.
* **`pipelines/`**: End-to-end runnable pipelines (e.g., `company_pipeline.py`, `financial_pipeline.py`, `technical_pipeline.py`).

---

### 4. `backend/features/`
Feature engineering services that compute standardized metrics from raw historical records.

* **`technical/`**: Computes moving averages, volatility indicators, and oscillators.
* **`fundamental/`**: Computes debt-to-equity, return on capital, margin trends, and valuation multiples.
* **`market/`**: Computes advance-decline breadth, index momentum, and market regime metrics.

---

### 5. `backend/providers/`
External integration adapters for fetching financial data.

* **`finedge/`**: Integration for corporate actions, company profiles, and index information.
* **`yahoo/`**: Real-time and historical OHLCV price bars for stocks and benchmark indices.
* **`rbi/`**: Reserve Bank of India scraper for risk-free G-Sec and Treasury bill rates.
* **`marketaux/`**: Financial news API integration.

---

### 6. `backend/orchestrator/`
Central workflow orchestration layer coordinating multi-agent execution pipelines.

* **`service.py`**: Executes end-to-end workflows: single-company analysis, portfolio construction, portfolio evaluation, and risk-driven rebalancing.
* **`schema.py`**: Data contracts for execution steps, workflow statuses, and canonical `WorkflowResult` objects.

---

### 7. `backend/api/`
FastAPI REST application serving HTTP endpoints for web and frontend integrations.

* **`main.py`**: FastAPI application entry point, CORS middleware, and API v1 router mounting.
* **`schemas.py`**: Pydantic request and response models with input validation.
* **`routes/analysis.py`**: Security analysis endpoints (`POST /api/v1/analysis/company`, `GET /api/v1/analysis/company/{symbol}`).
* **`routes/portfolio.py`**: Portfolio management endpoints (`/construct`, `/evaluate`, `/rebalance`).
* **`routes/runs.py`**: Workflow audit retrieval endpoints (`GET /api/v1/runs/{run_id}`).
* **`routes/health.py`**: Database connectivity and system health checks (`GET /api/v1/health`).

---

### 8. `backend/config/`
System settings and environment variables.

* **`settings.py`**: Reads `.env` configuration (database credentials, API keys, log levels).
* **`constants.py`**: Fixed domain values (risk-free rates, default constraint limits, confidence bands).

---

### 9. `scripts/`
Executable command-line scripts to verify functionality and test agents independently.

* `verify_system_orchestration.py`: End-to-end multi-agent orchestration and API workflow verification.
* `verify_portfolio_agent.py`: Tests portfolio construction and portfolio evaluation.
* `verify_portfolio_rebalance.py`: Tests risk change detection, rebalance calculations, and trade reconciliation.
* `verify_risk_reward_agent.py`: Verifies risk and return metrics for individual securities.

---

### 10. `tests/`
Automated test suite using `unittest` and `pytest`.

* `test_orchestrator.py`: Tests `OrchestrationService` workflows, evidence caching, and error handling.
* `test_api.py`: Tests FastAPI endpoints with `TestClient` for HTTP status codes, validation, and responses.
* `test_portfolio_agent.py`: Tests portfolio construction constraints and evaluation mathematics.
* `test_portfolio_rebalance.py`: Tests risk change detection, trade reconciliation, and cash accounting.
* Additional unit tests for providers, ETL loaders, and feature engines.
