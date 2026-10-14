# DynamiVest Development Roadmap

This document outlines the development phases of DynamiVest, detailing completed milestones and upcoming product deliverables.

---

## Project Vision

DynamiVest is an institutional-grade, AI-driven portfolio management system designed specifically for the Indian equity markets. It combines fundamental forensic accounting, quantitative technical analysis, news catalyst modeling, macroeconomic regime identification, and fiduciary portfolio optimization into an integrated, transparent decision platform.

---

## Phase Overview

* **Phase 1: Foundation & Data Infrastructure** (Completed)
* **Phase 2: Multi-Factor Feature Stores** (Completed)
* **Phase 3: Autonomous Specialist Research Agents** (Completed)
* **Phase 4: Risk & Reward Synthesis Layer** (Completed)
* **Phase 5: Portfolio Construction & Risk-Driven Rebalancing** (Completed)
* **Phase 6: System-Wide Orchestrator & REST API** (Completed)
* **Phase 7: Web Dashboard & Frontend Interface** (Next Phase)
* **Phase 8: Live Broker Execution & Continuous Monitoring** (Future Phase)

---

## Detailed Milestones

### Phase 1: Foundation & Data Infrastructure
*Status: Completed*

* Set up PostgreSQL database with relational schemas for companies, sectors, and data providers.
* Integrated Yahoo Finance API for historical daily and 4-hour OHLCV candles.
* Integrated FinEdge provider client for company reference data and index constituents.
* Built Reserve Bank of India (RBI) scraper for sovereign Treasury Bill and G-Sec yields.
* Created automated database migration runner (`runner.py`) with sequential migration scripts.
* Implemented ETL pipelines with automated deduplication and data validation.

---

### Phase 2: Multi-Factor Feature Stores
*Status: Completed*

* Built Technical Feature Store (`technical_features`): 14-period RSI, MACD, Moving Averages (20, 50, 200), Bollinger Bands, ATR, ADX.
* Built Fundamental Feature Store (`fundamental_features`): PE, PB, EV/EBITDA, ROE, ROCE, Debt-to-Equity, Free Cash Flow Yield, Piotroski F-Score.
* Built Market Feature Store (`market_features`): India VIX levels, Advance-Decline market breadth, benchmark trends.
* Enforced point-in-time calculation to eliminate look-ahead bias during historical evaluations.

---

### Phase 3: Autonomous Specialist Research Agents
*Status: Completed*

* **Fundamental Agent**: 5-pillar scorecard, forensic accounting anomaly checks, and cash flow bridge reconciliation.
* **Technical Agent**: Trend state identification, support and resistance mapping, and a GBM baseline price forecast.
* **News Intelligence Agent**: Entity resolution, catalyst categorization, and half-life decay modeling.
* **Market Intelligence Agent**: Macro regime detection (Bullish, Bearish, Sideways, Turbulent) and sector rotation quadrants.
* **Shared Evidence Store**: Persistent blackboard database (`agent_evidence_store`) with point-in-time query protection and request deduplication (`agent_data_requests`).

---

### Phase 4: Risk & Reward Synthesis Layer
*Status: Completed*

* Implemented Risk Engine: Annualized volatility, systematic beta ($\beta$), downside semi-variance, 1-day 95% Value at Risk (VaR), and Conditional VaR (CVaR).
* Implemented Return Engine: Multi-factor expected annual return incorporating earnings growth, valuation mean-reversion, and technical momentum.
* Implemented Synthesis Engine: Expected Sharpe ratio calculation and four-tier risk classification (`FAVORABLE`, `NEUTRAL`, `UNFAVORABLE`, `CRITICAL_RISK`).

---

### Phase 5: Portfolio Construction, Evaluation & Rebalancing
*Status: Completed*

* **Portfolio Construction**: SLSQP optimization solver supporting `MAX_SHARPE`, `MIN_VOLATILITY`, and `BALANCED` objectives subject to single-stock caps, minimum position sizes, and sector limits.
* **Portfolio Evaluation Engine**: Historical CAGR, Sharpe, Sortino, max drawdown, and Percentage Contribution to Risk (PCR) attribution.
* **Cash Buffer Accounting**: Explicit risk-free yield recognition ($R_f / 252$) for cash reserves, dampening portfolio drawdown during down markets.
* **Risk-Driven Rebalance Service**: Temporal risk change detection, fiduciary de-risking into cash buffers without forced churning, and exact rupee trade notional reconciliation.

---

### Phase 6: System-Wide Orchestrator & REST API
*Status: Completed*

* **Central Orchestration Service (`backend/orchestrator/service.py`)**:
  * Unified workflow entry points for Company Analysis, Portfolio Construction, Evaluation, and Rebalancing.
  * Thread-safe concurrency running specialist agents in parallel (~0.16s cached execution).
  * Persistent execution lineage and audit tracking (`orchestration_runs` table).
* **FastAPI Application (`backend/api/`)**:
  * Modular routers: `/api/v1/health`, `/api/v1/analysis`, `/api/v1/portfolio`, `/api/v1/runs`.
  * Auto-generated interactive Swagger UI at `/docs`.
  * Strict Pydantic input validation, CORS middleware for frontend communication, and standard response envelopes.
* **Automated Test Coverage**: 84 unit and integration tests passing.

---

### Phase 7: Web Dashboard & Frontend Interface
*Status: Next Phase*

* **Client Onboarding & Profile Configuration**:
  * Input investment capital (INR).
  * Select investment objective (Aggressive Growth, Balanced, Capital Preservation).
  * Configure custom constraint limits (max asset weight, sector caps, min cash buffer).
* **Portfolio Visualizer**:
  * Asset allocation breakdown and sector exposure charts.
  * Historical performance curve vs. NIFTY 50 benchmark.
  * Downside risk gauges (VaR, drawdown, downside beta).
* **Risk Monitor & Rebalance Console**:
  * Real-time alerts on holding risk upgrades or downgrades.
  * Interactive trade approval modal displaying reconciled buy/sell orders and rationale.
  * One-click rebalance execution or adjustments.

---

### Phase 8: Live Broker Execution & Continuous Monitoring
*Status: Future Phase*

* Integration with Indian stock brokers (Zerodha Kite Connect, Upstox, Groww) for direct order dispatch upon user confirmation.
* Automated periodic background checks (daily or weekly risk scan) notifying investors when portfolio risk drifts beyond target thresholds.
* Tax-loss harvesting and capital gains tax optimization during rebalance events.
