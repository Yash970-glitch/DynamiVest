# DynamiVest End-to-End Data Flow

This guide traces how data flows through DynamiVest from raw market sources to the web dashboard and portfolio trade orders.

---

## Overview

```
1. Market Sources       Yahoo Finance · FinEdge · RBI · NSE Filings · RSS/News Feeds
         │
         ▼
2. ETL & Cleaning       Deduplication, split/bonus adjustments -> price_history_clean
         │
         ▼
3. Feature Stores       technical_features · fundamental_features · market_*_features
         │
         ▼
4. Specialist Agents    Fundamental · Technical (+ ML) · News · Market Sentiment
         │              (saved point-in-time in agent_analyses)
         ▼
5. Risk & Reward        Synthesizes 4 specialists + RBI G-Sec -> risk/return/alpha
         │
         ▼
6. Portfolio Engine     Constructs · Evaluates · Rebalances (SLSQP + ₹0.00 audit)
         │
         ▼
7. FastAPI + Web UI     Interactive dashboards, Stock Screener & Classic view (/ui/)
```

---

## Step 1: Data Ingestion (`backend/providers/` & `backend/etl/`)
- **Stock & Index Prices:** Daily OHLCV candles for 2,300+ Indian companies and 20+ benchmark, sector, commodity, and FX series (`NIF50`, `NIF500`, `INDVIX`, `GOLD`, `CRUDEOIL`, `USDINR`, etc.).
- **Price Cleaning (`price_quality.py`):** Detects split/bonus breaks and suspect price jumps, writing adjusted daily series into `price_history_clean`.
- **Financial Statements:** Annual and quarterly `income_statement`, `balance_sheet`, and `cash_flow_statement` rows, with preferred-basis views so duplicate consolidated/standalone filings are resolved cleanly.
- **Risk-Free Rates:** Sovereign RBI 91-day T-Bill and 10-year G-Sec yields stored in `risk_free_rates`.
- **News & Filings:** Exchange announcements (`nse_announcement`), RSS feeds (`economic_times`, `moneycontrol`), `google_news`, `gdelt`, and `marketaux` stored in `news_items`, deduplicated into story clusters (`cluster_id`), linked to companies (`news_item_companies`), and scored (`news_item_scores`).

---

## Step 2: Feature Computation (`backend/features/`)
- **Technical Features:** Rolling returns, EMAs, RSI, MACD, ATR, drawdown, and volume ratios (`technical_features`).
- **Fundamental Features:** ROE, ROCE, margins, YoY/TTM growth, leverage, cash conversion, and valuation multiples (`fundamental_features`).
- **Market Features:** Index momentum/volatility (`market_index_features`) and cross-market advance/decline & EMA breadth (`market_breadth_features`).
- **News Event Returns:** Precomputed market-model abnormal returns (`CAR` over `[-5,-1]`, `[0,0]`, `[0,1]`, `[0,5]`, `[0,20]` vs `NIF500`) stored in `news_event_returns`.

---

## Step 3: Point-in-Time Enforcement (`backend/agents/common/`)
To make historical testing honest:
- Every agent accepts `as_of_date` and ignores any price, index, or news record dated after `as_of_date`.
- Financial statements are only visible once filed (`result_date`, or period end + 60 days for annual / + 45 days for quarterly).
- Historical runs never reuse snapshots generated with newer data, and live runs never reuse historical point-in-time snapshots.

---

## Step 4: Orchestration & Evidence Storage (`backend/orchestrator/`)
- `OrchestrationService` checks `agent_analyses` for valid cached outputs, runs any missing specialist agents in parallel threads, invokes `RiskRewardAgent`, and records full execution lineage in `orchestration_runs`.

---

## Step 5: Serving the Web UI & Screener (`backend/api/` & `frontend/`)
- FastAPI serves REST endpoints under `/api/v1/*` and static ES-module pages under `/ui/`.
- On startup, background threads warm the Technical Scanner (`technicals.py`) and Screener universe (`screener.py`) caches and periodically refresh Economic Times / Moneycontrol RSS feeds (`dashboard.py`).
- Every page clearly displays its data cut-off date (`data_as_of`) and labels heuristic estimates honestly.
