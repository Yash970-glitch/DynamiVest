# DynamiVest

An AI-assisted Indian stock research and portfolio management platform (NSE/BSE), built with FastAPI, PostgreSQL, and a fast local web interface.

DynamiVest brings together company financials, technical price structure, multi-source news, market regime tracking, risk-reward scoring, portfolio optimization, and a Screener.in-style stock screener in one place—while enforcing strict point-in-time data rules and honest accuracy reporting.

---

## How It Works (In Simple Terms)

DynamiVest splits equity research into specialized workers ("agents") that each look at one part of the picture, save their findings into PostgreSQL, and feed into decision tools:

```
  [ Fundamental ]     [ Technical ]     [ News & Sentiment ]     [ Market Sentiment ]
   Financials &        Price Trends,     Headlines, Filings       Market Health, VIX,
   Forensic Checks     S/R & ML Band     & Event Studies          RRG Sector Rotation
         │                   │                   │                        │
         └───────────────────┴───────────────────┴────────────────────────┘
                                         │
                                         ▼
                          [ Shared Evidence Store (Postgres) ]
                                         │
                                         ▼
                             [ Risk & Reward Agent ]
                     Risk Breakdown, CAPM Hurdle, Alpha & Scenarios
                                         │
                                         ▼
                        [ Portfolio Construction & Rebalancing ]
                     SLSQP Optimizer, Evaluation & Fiduciary Rebalance
                                         │
                                         ▼
                        [ FastAPI REST API + Web UI (/ui/) ]
```

---

## Web App Modules (`/ui/`)

Open **http://127.0.0.1:8000/ui/** once the server is running. Every page reads from your local PostgreSQL database (no external build step required).

1. **Home & Market Pulse (`#/`)**:
   - NIFTY 50 stock ticker, major index cards, India VIX & commodities/FX strip (Gold, Silver, Crude Oil, Copper, USD/INR), interactive TradingView Lightweight Charts, market breadth, sector heatmap, and sector rotation table.
2. **Stock Screener (`#/m/screener`)**:
   - Screener.in-style filter engine across all 2,300+ companies using valuation, profitability, growth, cash-flow, and technical metrics.
   - Includes 1-click preset screens, quick-add metric chips, **inline editable filter values & operators**, a custom condition builder, a collapsible boolean formula editor (`AND` / `OR` / parentheses), saved screens, editable columns, cohort medians, and CSV export.
3. **Technical Analyst (`#/m/technical`)**:
   - Universe scanner ranked by technical strength plus per-stock candlestick charts with support/resistance levels, EMAs, historical analog paths, and 21-day ML forecast bands.
4. **Fundamental Analyst (`#/m/fundamental`)**:
   - Screener-style Profit & Loss, Balance Sheet, Cash Flow, and Ratios with year-on-year growth on every line (`₹ crore` + TTM), plus the agent's detailed thesis, scorecard, forensic checks, and peer comparison.
5. **News & Sentiment (`#/m/news-sentiment`)**:
   - Filters out routine disclosure noise to highlight actionable catalysts (earnings, order wins, M&A, ratings, regulatory news), shows **News vs Price alignment**, lexicon scoring drivers, deduplicated weighted stories, relative benchmark behaviour, and abnormal-return event studies.
6. **Market Sentiment (`#/m/market-sentiment`)**:
   - Market regime diagnostics (health, trend, breadth, volatility, macro stress), transition probabilities, Relative Rotation Graph (RRG), 20-day forward sector bias, cross-asset spillovers, historical market analogues, and clickable regime history timeline.
7. **Risk & Reward (`#/m/risk-reward`)**:
   - Universe Risk-vs-Return scatter plot, RBI 10Y G-Sec yield curve, and per-company 9-factor risk breakdown, CAPM hurdle, 12-month return attribution, tail risk (`VaR` / `CVaR` / drawdown), Bull/Base/Bear scenarios, and peer alternatives.
8. **Construction & Rebalancing (`#/m/portfolio`)**:
   - Pre-loaded with stored portfolio runs plus interactive tools to **Construct** constrained optimal portfolios (`MAX_SHARPE`, `MIN_VOLATILITY`, `RISK_PARITY`, `EQUAL_WEIGHT`), **Evaluate** historical risk/return & risk contribution (`PCR`), and run **Risk-Driven Fiduciary Rebalancing** with exact `₹0.00` accounting reconciliation.
9. **Classic Single-Company View (`/ui/classic/`) & News / Indices Views (`#/news`, `#/indices`)**:
   - Full cited explanation view (optional local Ollama LLM) and dedicated index/news browsers.

---

## Model Validation & Honesty Rules

DynamiVest separates what models do well from where they are uncertain:

- **Point-in-Time Discipline:** Every agent accepts `as_of_date`. Prices and indicators stop at that date, and financial statements only count once filed (`result_date`, or period end + 60 days annual / + 45 days quarterly).
- **Technical + Fundamental 21-Day Ensemble (`xs-drift-v2`, [technical_walkforward.md](reports/technical_walkforward.md)):**
  - Trained walk-forward across `2,492,089` stock-days (`2,072` NSE stocks) using 38 cross-sectional technical, OHLCV, liquidity, sector-relative, and point-in-time fundamental features.
  - On the strict out-of-sample holdout (`2024-10-22` to `2026-09-09`): **80.1% coverage** for its 80% interval (target `80%`), **IC `0.081` (`t = 3.80`)**, **`3.68%`** top-minus-bottom decile 21-day spread (**`78.9%`** long-short win rate across holdout periods), and **`48.7%`** all-stock directional hit rate (**`51.6%`** full 2022–2026 period).
- **News Event Study ([news_event_study.md](reports/news_event_study.md)):**
  - Across `103,097` story-company events (`NIF500` benchmark), raw headline tone shows ~50.5% short-term direction agreement (`0.018` Spearman correlation)—meaning news tone is best used as qualitative/event context rather than an automated trading trigger.
- **Grounded Explanations:** The local explainer drops any sentence containing a number not found in the cited agent data.

---

## Getting Started

### 1. Prerequisites
- Python 3.11+
- PostgreSQL 15+

### 2. Setup
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Configure `.env` (see `.env.example`):
```env
DB_NAME=dynamivest
DB_USER=postgres
DB_PASSWORD=your_password
DB_HOST=localhost
DB_PORT=5432
```

Run database migrations:
```bash
.venv/bin/python -m backend.database.migrations.runner
```

### 3. Optional Data Refresh & Model Training
```bash
.venv/bin/python scripts/run_price_quality.py              # clean split/bonus breaks in price history
.venv/bin/python scripts/train_technical_model.py          # walk-forward train + validate (models/technical/)
.venv/bin/python scripts/refresh_news.py feeds             # Economic Times + Moneycontrol RSS
.venv/bin/python scripts/run_event_study.py                # compute abnormal returns for news events
```

### 4. Run the Live App & API
```bash
.venv/bin/uvicorn backend.api.main:app --host 127.0.0.1 --port 8000
```
- **Web App:** http://127.0.0.1:8000/ui/
- **Classic UI:** http://127.0.0.1:8000/ui/classic/
- **Swagger API Docs:** http://127.0.0.1:8000/docs
- **Health Check:** http://127.0.0.1:8000/api/v1/health

---

## Running Tests & Verification
```bash
.venv/bin/python -m pytest -q
.venv/bin/python scripts/verify_system_orchestration.py
.venv/bin/python scripts/verify_portfolio_agent.py
.venv/bin/python scripts/verify_portfolio_rebalance.py
```

---

## Documentation (`docs/`)
- [01_Database_Schema.md](docs/01_Database_Schema.md) — PostgreSQL tables, migrations, and views.
- [02_Project_Structure.md](docs/02_Project_Structure.md) — Plain-English guide to every folder in `backend/` and `frontend/`.
- [03_Agent_Specifications.md](docs/03_Agent_Specifications.md) — What each of the 6 agents (+ Explainer) takes in and produces.
- [04_Data_Flow.md](docs/04_Data_Flow.md) — How data moves from market feeds to portfolio trade tickets.
- [05_API_Contracts.md](docs/05_API_Contracts.md) — All REST API routes and data shapes.
- [06_Development_Roadmap.md](docs/06_Development_Roadmap.md) — Completed phases and future ideas.
