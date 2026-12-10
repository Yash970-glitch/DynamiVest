# DynamiVest Project Structure

A plain-English guide to where everything lives in DynamiVest.

---

## Top-Level Layout

```
DynamiVest/
├── backend/          # Python backend: agents, API routes, database, ETL, and ML models
├── frontend/         # Static web app (/ui/ and /ui/classic/) using vanilla ES modules
├── docs/             # Project documentation
├── models/           # Trained walk-forward ML artifacts (generated locally, gitignored)
├── reports/          # Validation reports (technical_walkforward.md, news_event_study.md)
├── scripts/          # CLI runners for ETL, training, news refresh, and verification
├── tests/            # Automated pytest/unittest suite
├── requirements.txt  # Python packages
└── README.md         # Quick-start guide
```

---

## 1. `frontend/` — The Web Application
Zero build step required; served directly by FastAPI at `/ui/`.

- `index.html`, `css/app.css`: App shell, dark/light terminal styling, layout grids.
- `js/main.js`: Sign-in/intro screen, sidebar navigation, top search bar, and hash router (`#/...`).
- `js/util.js`: API fetch wrapper, caching, number/date/INR formatting, SVG sparklines, icons.
- `js/components/`: Reusable widgets (`indexChart.js` using TradingView Lightweight Charts, `newsFeed.js`).
- `js/pages/`:
  - `home.js`: NIFTY 50 ticker, index cards, India VIX & commodities, chart, market pulse & heatmap.
  - `indices.js`: Full index directory and candlestick chart browser.
  - `modules.js`: Agent Dashboard (`#/hub`) showing coverage across all agents, plus `#/news`.
  - `screener.js`: Screener.in-style stock screener with editable inline filters, presets, and CSV export.
  - `fundamental.js`: Financial statements with YoY growth, TTM, peer benchmarks, and agent report.
  - `technical.js`: Universe technical scanner and per-stock chart with S/R, analogs, and ML bands.
  - `newsSentiment.js`: Actionable catalyst feed, News-vs-Price alignment, weighted stories, and event studies.
  - `marketSentiment.js`: Regime scorecards, RRG sector rotation plot, cross-asset spillovers, and timeline.
  - `riskReward.js`: Universe Risk-vs-Return scatter, RBI G-Sec curve, 9-factor risk, and scenarios.
  - `portfolio.js`: Stored portfolio browser + interactive Construction, Evaluation, and Rebalance forms.
  - `settings.js`: Theme, display name, number format, and news auto-refresh settings.
- `classic/`: Earlier single-company analysis view (`/ui/classic/`) with cited LLM explanations.
- `vendor/`: Vendored TradingView Lightweight Charts library.

---

## 2. `backend/api/` — FastAPI Server & REST Routes
Entry point is `main.py` (serves `/api/v1/*`, `/docs`, `/redoc`, `/ui/`, and starts background RSS news refresh & cache warmup).

- `routes/health.py`: System and PostgreSQL health check (`/api/v1/health`).
- `routes/dashboard.py`: Home dashboard data (indices, breadth, heatmap, live news feed, freshness, agent counts).
- `routes/fundamentals.py`: Screener-style P&L, Balance Sheet, Cash Flow, TTM, and industry peers.
- `routes/technicals.py`: Universe scanner, empirical setup track records, and per-stock chart/forecast payload.
- `routes/news_hub.py`: Decision-oriented news overview, actionable catalyst feed, and company dossiers.
- `routes/market_hub.py`: Stored Market Sentiment snapshots, historical regime timeline, and refresh trigger.
- `routes/risk_reward_hub.py`: Universe Risk & Reward matrix, RBI G-Sec history, and company risk/return details.
- `routes/portfolio.py`: Stored portfolio archive plus live `POST /construct`, `/evaluate`, `/rebalance`.
- `routes/screener.py`: Safe boolean query parser and cached universe filter engine.
- `routes/analysis.py`, `routes/runs.py`, `routes/insights.py`: Multi-agent run triggers, background jobs, and cited LLM explainer.

---

## 3. `backend/agents/` — Autonomous Intelligence & Decision Agents
- `common/`: Shared evidence store (`agent_analyses`), request deduplication, symbol resolver, and SEBI LODR point-in-time filing rules (`point_in_time.py`).
- `fundamental/`: Statement normalizer, 5-pillar scorecard, forensics, cash-flow bridge, and research report generator.
- `technical/`: Deterministic indicators, support/resistance detection, pattern analogs, GBM baseline, and `ml/` walk-forward forecasting package (`dataset.py`, `model.py`, `walkforward.py`, `forecaster.py`).
- `news/`: Lexicon scorer (`lexicon.py`), multi-source `NewsHub`, catalyst engine, and event study runner.
- `market_sentiment/`: Regime classifier, RRG sector rotation, 20D sector forward bias, cross-asset spillover, and historical analogues.
- `risk_reward/`: 9-factor risk decomposition, CAPM hurdle, multi-horizon return attribution, scenarios, and peer alternatives.
- `portfolio/`: SLSQP portfolio optimizer, historical portfolio evaluator, temporal risk shift monitor, and fiduciary cash-preserving rebalancer.
- `explainer/`: Grounded narrative generator using local Ollama LLM with strict numeric fact verification.

---

## 4. `backend/database/`, `backend/etl/`, `backend/features/`, `backend/providers/`, `backend/orchestrator/`
- `database/`: PostgreSQL connection helper and 17 ordered SQL migrations (`001`–`017`) + `runner.py`.
- `etl/`: Cleaning and loading pipelines, including `price_quality.py` (split/bonus & bad-candle cleanup into `price_history_clean`).
- `features/`: Computes `technical_features`, `fundamental_features`, `market_breadth_features`, and `market_index_features`.
- `providers/`: Adapters for Yahoo Finance, FinEdge, RBI G-Sec yields, Marketaux, Google News, NSE announcements, GDELT, and RSS feeds.
- `orchestrator/`: `OrchestrationService` coordinates parallel agent runs and logs lineage in `orchestration_runs`.
- `analytics/`: Market-model abnormal return (`CAR`) and relative-behaviour math (`market_model.py`).
