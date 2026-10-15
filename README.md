# DynamiVest

Institutional-grade, multi-agent AI wealth and portfolio management system for Indian equities (NSE/BSE).

DynamiVest combines fundamental forensic accounting, quantitative technical analysis, news catalyst modeling, macroeconomic regime identification, and fiduciary portfolio optimization into an integrated, transparent decision platform.

---

## Architecture Overview

DynamiVest is organized into specialized autonomous intelligence agents coordinated through a shared evidence store:

```
[ Fundamental Agent ]  [ Technical Agent ]  [ News Agent ]  [ Market Intelligence Agent ]
            \                 |                 |                 /
             \                |                 |                /
              ▼               ▼                 ▼               ▼
                       [ Evidence Store & Data Request Bus ]
                                        │
                                        ▼
                          [ Risk & Reward Agent ]
                                        │
                                        ▼
                       [ Portfolio Management Agent ]
                       ├── Portfolio Construction (SLSQP Optimizer)
                       ├── Portfolio Evaluation (CAGR, Sharpe, Drawdown, PCR Attribution)
                       └── Risk-Driven Rebalancing (Fiduciary Capital Preservation)
                                        │
                                        ▼
                       [ Central Orchestration Service ]
                                        │
                                        ▼
                         [ FastAPI REST API (/api/v1) ]
```

---

## Core Capabilities

1. **Deterministic Single-Company Analysis**:
   - Synthesizes Fundamental, Technical, News, and Market Sentiment agents into an expected return, risk profile, and conviction rating.
2. **Constrained Portfolio Construction**:
   - Solves for optimal asset weights under user-specified capital, max asset caps, sector limits, and mandatory cash buffer reserves.
3. **Portfolio Historical & Tail-Risk Evaluation**:
   - Audits CAGR, realized volatility, Sharpe ratio, Sortino ratio, 1-day 95% VaR/CVaR, and Percentage Contribution to Risk (PCR).
   - Accounts for risk-free daily interest ($R_f / 252$) on cash reserves.
4. **Fiduciary Risk-Driven Rebalancing**:
   - Compares temporal risk metrics across portfolio holdings.
   - Preserves healthy assets without forced stock churning (`[HOLD]`).
   - Liquidates high-risk holdings directly into the cash buffer to wait for favorable market regimes.
   - Enforces exact rupee trade notional reconciliation with ₹0.00 discrepancy.

---

## Getting Started

### 1. Prerequisites
* Python 3.11+
* PostgreSQL 15+

### 2. Installation
Clone the repository and set up your virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Database Configuration
Configure database access in `.env`:

```env
DB_NAME=dynamivest
DB_USER=postgres
DB_PASSWORD=your_password
DB_HOST=localhost
DB_PORT=5432
```

Run database migrations:

```bash
python -m backend.database.migrations.runner
```

---

## Running Locally (web UI + API)

```bash
python -m backend.database.migrations.runner        # applies migrations 013-015 (price quality, news hub, event returns)
.venv/bin/python scripts/run_price_quality.py         # fix split/bonus breaks and mixed-security segments
.venv/bin/python scripts/train_technical_model.py     # walk-forward train + validate (writes models/technical/)
.venv/bin/python scripts/refresh_news.py feeds        # Economic Times + Moneycontrol RSS
.venv/bin/python scripts/refresh_news.py nse-backfill --years 2   # NSE filings history (slow, resumable)
.venv/bin/python scripts/run_event_study.py           # price reaction to news (reports/news_event_study.md)
ollama serve & ollama pull qwen2.5:3b                 # optional: local LLM for cited explanations
.venv/bin/uvicorn backend.api.main:app --host 127.0.0.1 --port 8000
```

Then open **http://127.0.0.1:8000/ui/**. The app opens with a landing screen, then the home dashboard:
a NIFTY 50 stock ticker, index cards with a compact news box, an India VIX and commodities strip, an index
chart built on TradingView Lightweight Charts (drag to pan, scroll to zoom, 1D/1W/1M candles, EMAs) with
1D to 5Y performance, and the market pulse (regime, breadth, news tone, sector heatmap and rotation).
The **Fundamental Analyst** page (`#/m/fundamental`) searches any NIFTY 500 company and shows its profit &
loss, balance sheet, cash flow and ratios with year-on-year growth for every line (Rs crore, TTM column,
compounded growth), plus a Detailed analysis view with the agent's research report, scores, forensic checks
and an industry peer comparison. Other agent pages are placeholders until they are designed.
Every number comes from Postgres through `/api/v1/dashboard/*` and `/api/v1/fundamentals/*`; nothing is live,
and each block shows the date its data ends. While the server runs it fetches the Economic Times and
Moneycontrol RSS feeds every 10 minutes (`DYNAMIVEST_NEWS_AUTOREFRESH=0` turns that off,
`DYNAMIVEST_NEWS_REFRESH_MINUTES` changes the interval). Lightweight Charts is vendored in
`frontend/vendor/` under its Apache-2.0 licence, so the app needs no build step or internet access.

The earlier single-company UI is at **/ui/classic/**: pick a stock and it runs the agents and shows the
overview, cited explanation, fundamental report, technical forecast, news and market regime.
Deep links work: `/ui/classic/#TCS@2025-03-03/fundamental`. The new app's search opens companies there.

Environment options: `DYNAMIVEST_LLM_MODEL` (default `qwen2.5:3b`), `OLLAMA_HOST`, `DYNAMIVEST_API_KEY`
(require `X-API-Key` on `/api/v1`), `DYNAMIVEST_CORS_ORIGINS`.

### Honesty and point-in-time rules

* Every agent takes `as_of_date`. Prices, features and index data are cut at that date; financial statements
  count only once filed (result date, else period end + 60 days annual / + 45 days quarterly).
* Historical runs never reuse evidence computed with later data, and live runs never reuse historical snapshots.
* The technical forecaster is selected and scored by walk-forward validation; see
  `reports/technical_walkforward.md`. It shows no reliable directional skill out of sample, and says so.
* Expected returns and scenario probabilities remain heuristic and are flagged `is_heuristic` with a methodology.
* The explainer keeps a sentence only if every number in it is found in the cited data.

---

## Running the API Server

Start the local FastAPI development server:

```bash
.venv/bin/uvicorn backend.api.main:app --host 127.0.0.1 --port 8000 --reload
```

Once running:
* **Interactive Swagger UI**: `http://localhost:8000/docs`
* **Alternative ReDoc Documentation**: `http://localhost:8000/redoc`
* **Health Check**: `http://localhost:8000/api/v1/health`

---

## Running Verification Scripts & Tests

### Verification Scripts
* **System-Wide Orchestration & API Endpoints**:
  ```bash
  .venv/bin/python scripts/verify_system_orchestration.py
  ```
* **Portfolio Construction & Evaluation**:
  ```bash
  .venv/bin/python scripts/verify_portfolio_agent.py
  ```
* **Risk-Driven Portfolio Rebalance**:
  ```bash
  .venv/bin/python scripts/verify_portfolio_rebalance.py
  ```

### Automated Test Suite
Run the test suite (uses the local Postgres for the DB-backed tests):

```bash
.venv/bin/python -m pytest -q
```

---

## Documentation

Comprehensive technical documentation is available in the `docs/` folder:
* [01_Database_Schema.md](docs/01_Database_Schema.md): PostgreSQL schema and 12 database migrations.
* [02_Project_Structure.md](docs/02_Project_Structure.md): Directory breakdown and module responsibilities.
* [03_Agent_Specifications.md](docs/03_Agent_Specifications.md): Specifications for all 6 autonomous agents.
* [04_Data_Flow.md](docs/04_Data_Flow.md): End-to-end data lifecycle from providers to trade orders.
* [05_API_Contracts.md](docs/05_API_Contracts.md): Data schemas, Pydantic contracts, and REST API envelopes.
* [06_Development_Roadmap.md](docs/06_Development_Roadmap.md): Project phases, completed milestones, and upcoming UI features.
