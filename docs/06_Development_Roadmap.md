# DynamiVest Development Roadmap

This document tracks what has been built in DynamiVest and what optional future extensions remain.

---

## Project Summary

DynamiVest is a complete, locally hosted Indian equities (NSE/BSE) research and portfolio management platform. It combines PostgreSQL data pipelines, six specialized analysis and portfolio agents, a walk-forward validated forecasting model, a REST API, and a full interactive web workspace.

---

## Phase Overview

- **Phase 1: Database & Data Ingestion** — Completed
- **Phase 2: Feature Stores (Technical, Fundamental, Market)** — Completed
- **Phase 3: Specialist Research Agents & Shared Evidence Store** — Completed
- **Phase 4: Risk & Reward Synthesis Layer** — Completed
- **Phase 5: Portfolio Construction, Evaluation & Rebalancing** — Completed
- **Phase 6: Central Orchestrator, REST API & Cited Explainer** — Completed
- **Phase 7: Interactive Web App, All Agent UIs, Stock Screener & ML Upgrade** — Completed
- **Phase 8: Live Broker Execution & Alerts** — Optional Future Work

---

## Completed Milestones

### Phases 1–2: Data & Feature Infrastructure
- PostgreSQL schema with 17 SQL migration scripts (`001` through `017`), including clean prices (`price_history_clean`), preferred financial statement views, news store tables, RBI G-Sec rates, and audit tables.
- ETL pipelines for NSE/BSE universe companies, OHLCV prices, financial statements, RBI 91D/10Y yields, and multi-source news (Economic Times, Moneycontrol, Google News, NSE filings, GDELT).
- Point-in-time feature stores (`technical_features`, `fundamental_features`, `market_breadth_features`, `market_index_features`).

### Phases 3–5: Specialist Agents, Risk & Reward, and Portfolio Engine
- **Fundamental Agent:** 5-pillar scorecard, forensic checks, cash-flow bridge, Screener-style financial growth, and peer comparison.
- **Technical Agent:** Indicators, support/resistance zones, historical pattern analogs, and walk-forward ML forecast (`xs-drift-v2`).
- **News & Sentiment Agent:** Deduplicated multi-source sentiment, catalyst extraction, lexicon scoring with rationale, and market-model event studies (`news_event_returns`).
- **Market Sentiment Agent:** Regime health scoring, transition probabilities, RRG sector rotation, 20D forward sector bias, cross-asset spillovers, and historical market analogues.
- **Risk & Reward Agent:** 9-factor risk breakdown, CAPM hurdle rates, multi-horizon expected returns, VaR/CVaR, scenarios, and 4-agent conflict detection.
- **Portfolio Agent:** SLSQP constrained optimizer (`MAX_SHARPE`, `MIN_VOLATILITY`, `RISK_PARITY`, `EQUAL_WEIGHT`), historical evaluation with PCR risk attribution, and fiduciary risk-driven rebalancing with `₹0.00` cash/trade reconciliation.

### Phase 6: Orchestrator, FastAPI Backend & Grounded Explainer
- Parallel agent orchestration (`OrchestrationService`) with `orchestration_runs` lineage tracking.
- FastAPI REST server (`/api/v1/*`) with Swagger docs at `/docs`.
- Grounded local LLM explainer (`ExplainerAgent`) that removes any sentence whose numbers cannot be verified in cited outputs.

### Phase 7: Full Web Application (`/ui/`) & Forecasting Upgrade
- **Home & Market Overview:** Live ticker tape, index cards, India VIX & commodities strip, TradingView Lightweight Charts, market breadth, sector heatmap, and sector rotation.
- **All 6 Agent Workspaces:** Fundamental Analyst, Technical Analyst, News & Sentiment Decision Dossier, Market Sentiment & RRG, Risk & Reward Matrix, and Construction & Rebalancing Console.
- **Screener.in-Style Stock Screener (`#/m/screener`):** 38 metrics, preset screens, inline editable filter numbers and operators, custom condition builder, formula editor with autocomplete, saved screens, cohort medians, and CSV export.
- **Walk-Forward Model Upgrade (`xs-drift-v2`):** Combined 26 technical/OHLCV/sector-relative features with 12 point-in-time annual fundamental ratios in a Ridge + Boosted ensemble, improving holdout IC (`0.081`), decile spread (`3.68%`), interval coverage (`80.1%`), and long-short win rate (`78.9%`).

---

## Optional Future Ideas (Phase 8)
- Direct broker integration (e.g., Zerodha Kite Connect) for placing approved rebalance orders.
- Automated scheduled daily/weekly risk-drift alerts via email or chat.
- Capital-gains tax and lot-level tax-loss harvesting awareness during rebalancing.
