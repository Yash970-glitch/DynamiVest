# DynamiVest API Endpoints & Contracts

All backend APIs are served under `/api/v1` by FastAPI (`backend/api/main.py`). Interactive Swagger docs are available at `/docs` when the server is running.

---

## 1. System & Health
- **`GET /api/v1/health`**: Checks PostgreSQL connectivity, registered companies count, applied migrations, and active services.

---

## 2. Home Dashboard, Indices & Live News Feed (`routes/dashboard.py`)
- **`GET /api/v1/dashboard/freshness`**: Latest stored dates across indices, stock prices, news, statements, and agent analyses.
- **`GET /api/v1/dashboard/indices`**: Latest quotes, sparklines, and `1D`–`5Y` returns for all stored indices, commodities, and `USDINR`.
- **`GET /api/v1/dashboard/indices/{symbol}/candles`**: Full daily OHLCV candles and 20D volatility for one index.
- **`GET /api/v1/dashboard/market-overview`**: Combines latest `MARKET_INTELLIGENCE` regime, stock/index breadth, India VIX, sector heatmap, cross-asset strip, and 7-day news tone.
- **`GET /api/v1/dashboard/stock-tape`**: Constituents tape (default `NIF50`).
- **`GET /api/v1/dashboard/agents`**: Coverage counts and last run timestamps for every agent and the screener universe.
- **`GET /api/v1/dashboard/news`** / **`POST /api/v1/dashboard/news/refresh-now`** / **`GET|POST /api/v1/dashboard/news/auto-refresh`**: Paginated news feed and RSS auto-refresh controls.

---

## 3. Stock Screener (`routes/screener.py`)
- **`GET /api/v1/screener/meta`**: Returns all 38 supported metrics (with Screener.in aliases), 7 preset screens, sectors, and index universes.
- **`POST /api/v1/screener/query`**: Evaluates Screener.in boolean filter queries (`AND`, `OR`, parentheses, comparisons) with optional index, sector, symbol search, sorting, and pagination.

---

## 4. Fundamental & Technical Workspaces (`routes/fundamentals.py`, `routes/technicals.py`)
- **`GET /api/v1/fundamentals/covered`**: Recently analysed companies and largest companies by market cap.
- **`GET /api/v1/fundamentals/{symbol}/statements?period=annual|quarterly`**: P&L, Balance Sheet, Cash Flow, Ratios, TTM figures, YoY growth, and compounded CAGRs.
- **`GET /api/v1/fundamentals/{symbol}/peers`**: Industry/sector peer valuation and quality comparison with medians.
- **`GET /api/v1/technicals/scan`**: Scores and ranks the universe by technical strength with setup filters and empirical 20-day track records.
- **`GET /api/v1/technicals/{symbol}`**: OHLCV candles, S/R zones, setup analogs, ML forecast bands (`xs-drift-v2`), and past forecast accuracy.

---

## 5. News & Sentiment, Market Sentiment & Risk-Reward Hubs
- **`GET /api/v1/news-hub/overview`** & **`GET /api/v1/news-hub/company/{symbol}`**: Actionable catalyst feed, News-vs-Price alignment, deduplicated weighted stories, relative behaviour, and event study abnormal returns.
- **`GET /api/v1/market-hub/overview`** & **`POST /api/v1/market-hub/refresh`**: Full `MARKET_INTELLIGENCE` regime report, RRG sector rotation, cross-asset spillovers, historical analogues, and stored regime timeline.
- **`GET /api/v1/risk-reward/overview`** & **`GET /api/v1/risk-reward/company/{symbol}`**: Universe Risk-vs-Return matrix, RBI 10Y G-Sec yield curve, 9-factor risk breakdown, CAPM hurdle, scenarios, and snapshot history.

---

## 6. Multi-Agent Orchestration & Classic Insights (`routes/analysis.py`, `routes/insights.py`, `routes/runs.py`)
- **`POST /api/v1/analysis/company`** / **`GET /api/v1/analysis/company/{symbol}`**: Runs or retrieves full 4-specialist + Risk & Reward analysis in a standard `APIResponseEnvelope`.
- **`GET /api/v1/fundamental/{symbol}`**, **`GET /api/v1/technical/{symbol}`**, **`GET /api/v1/news/{symbol}`**, **`GET /api/v1/market`**: Direct specialist outputs.
- **`POST /api/v1/jobs/analysis`**, **`GET /api/v1/jobs/{job_id}`**, **`POST /api/v1/explain`**: Background full analysis jobs and cited LLM explanations.
- **`GET /api/v1/runs/{run_id}`**: Retrieves orchestration lineage and execution timings.

---

## 7. Portfolio Construction, Evaluation & Rebalancing (`routes/portfolio.py`)
- **`GET /api/v1/portfolio/stored`** & **`GET /api/v1/portfolio/stored/{analysis_id}`**: Lists and loads stored portfolio construction, evaluation, and rebalance audits from PostgreSQL.
- **`POST /api/v1/portfolio/construct`**: Builds an optimal portfolio (`MAX_SHARPE`, `MIN_VOLATILITY`, `RISK_PARITY`, `EQUAL_WEIGHT`) under asset, sector, and cash buffer constraints.
- **`POST /api/v1/portfolio/evaluate`**: Audits historical CAGR, Sharpe, Sortino, drawdown, VaR/CVaR, and Percentage Contribution to Risk (`PCR`).
- **`POST /api/v1/portfolio/rebalance`**: Runs temporal risk shift detection, preserves healthy assets, routes excess risk into cash, and outputs reconciled INR trade orders (`accounting_discrepancy = 0.00`).
