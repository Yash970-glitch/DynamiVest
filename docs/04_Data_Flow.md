# DynamiVest End-to-End Data Flow Documentation

This document explains how data moves through DynamiVest, from raw provider ingestion to final portfolio trade recommendations.

---

## Data Pipeline Lifecycle

```
[ External Data Providers ]
(Yahoo Finance, FinEdge, RBI, Marketaux)
           │
           ▼
[ ETL Pipelines & Validation ]
(Deduplication, Cleaning, Type Conversion)
           │
           ▼
[ PostgreSQL Relational Database ]
(Historical Prices, Financial Statements, Indices, Rates)
           │
           ▼
[ Feature Stores ]
(Technical, Fundamental, and Market Features)
           │
           ▼
[ Specialist Intelligence Agents ]
(Fundamental, Technical, News, Market Intelligence)
           │
           ▼
[ Shared Evidence Store & Request Bus ]
(Point-in-Time Snapshots, Deduplicated Queries)
           │
           ▼
[ Risk & Reward Synthesis Engine ]
(Volatility, Beta, Drawdown, VaR, Multi-Factor Expected Return)
           │
           ▼
[ Portfolio Construction, Evaluation & Rebalancing ]
(SLSQP Optimization, Risk Change Detection, Reconciled Trade Orders)
```

---

## Step 1: External Data Ingestion

Raw market data originates from four primary external providers:
* **Yahoo Finance API**: Daily and intraday OHLCV price series for Indian securities and indices.
* **FinEdge Client**: Corporate filings, industry classifications, quarterly announcements, and index constituents.
* **Reserve Bank of India (RBI)**: Sovereign risk-free yields (91-day Treasury Bills and 10-year G-Sec).
* **Marketaux / News Feeds**: Financial news headlines, regulatory updates, and corporate press releases.

Each external call is managed through dedicated provider adapters in `backend/providers/` with retry logic, rate limiting, and response parsing.

---

## Step 2: ETL Pipelines and Validation

Before any data is written to the database, it passes through the ETL validation layer in `backend/etl/`:
* **Validation**:
  * Date checks to reject impossible future dates or corrupted timestamps.
  * Price sanity bounds (e.g., high must be greater than low, volume cannot be negative).
  * Interest rate sanity filters (e.g., rejecting G-Sec yields outside normal bounds of 2.0% to 16.0%).
* **Deduplication**:
  * Uses unique composite keys (such as `company_id + candle_datetime + timeframe`) with `ON CONFLICT DO UPDATE` or `ON CONFLICT DO NOTHING` to prevent duplicate rows.
* **Persistence**:
  * Writes verified clean records into core tables: `price_history`, `balance_sheet`, `income_statement`, `cash_flow`, `market_indexes`, and `risk_free_rates`.

---

## Step 3: Feature Store Computation

Raw historical data is transformed into pre-computed feature tables by services in `backend/features/`:
* **Technical Features**: 14-period RSI, MACD lines and histograms, moving averages (20, 50, 200 SMA/EMA), Bollinger Bands, and Average True Range (ATR).
* **Fundamental Features**: Trailing PE, PB, EV/EBITDA, ROE, ROCE, debt-to-equity, free cash flow yield, and Piotroski F-Scores.
* **Market Features**: India VIX readings, advance-decline market breadth, index momentum, and sector rotation indicators.

Storing these features in dedicated tables accelerates agent queries and ensures deterministic calculations across all agents.

---

## Step 4: Specialist Agent Evidence Generation

Four autonomous agents inspect the features independently:
* **Fundamental Agent**: Runs statement normalization, 5-pillar scorecard evaluations, forensics, and cash flow bridges.
* **Technical Agent**: Evaluates price momentum, multi-timeframe trends, support/resistance levels, and ML pattern signals.
* **News Agent**: Resolves mentioned entities, classifies news catalysts, and applies half-life impact models.
* **Market Intelligence Agent**: Identifies macro regimes (Bullish, Bearish, Sideways, Turbulent) and sector rotation quadrants.

Each agent packages its findings into a standardized JSON evidence payload called an `AnalysisSnapshot`.

---

## Step 5: Shared Evidence Store & Request Bus

The specialist agents communicate through a shared blackboard pattern implemented in `backend/agents/common/`:
* **Evidence Store (`agent_evidence_store`)**:
  * Every completed analysis snapshot is persisted with its `symbol`, `agent_name`, `as_of_date`, and full JSON payload.
  * Downstream agents retrieve prior specialist evidence directly from this table, eliminating duplicate calculations.
* **Data Request Bus (`agent_data_requests`)**:
  * When an agent needs a dataset that is not yet ready, it publishes a request.
  * If another agent has already requested the exact same dataset, the request is joined and deduplicated, preventing multiple concurrent fetches for the same ticker.
* **Point-in-Time Integrity**:
  * Every agent takes `as_of_date`. Prices, features and index data are filtered to candles on or before it.
  * Financial statements are used only once filed: `result_date` when known, otherwise period end + 60 days (annual) or + 45 days (quarterly), per SEBI LODR. See `backend/agents/common/point_in_time.py`.
  * Evidence-store reuse for a historical date only matches snapshots tagged with the same `pit_as_of`.

---

## Step 6: Risk & Reward Synthesis

The Risk & Reward Agent (`backend/agents/risk_reward/`) consumes specialist evidence and historical return series:
1. **Risk Engine**:
   * Computes annualized volatility and covariance matrices over a 252-day window.
   * Calculates systematic beta ($\beta$) against NIFTY 50 and downside semi-variance.
   * Calculates 1-day 95% Value at Risk (VaR) and Conditional VaR (CVaR).
2. **Return Engine**:
   * Synthesizes earnings growth, valuation mean-reversion, dividend yield, and technical trend into an annual expected return ($E[R]$).
3. **Synthesis Engine**:
   * Subtracts the daily risk-free rate ($R_f$) from expected return to calculate the Expected Sharpe Ratio.
   * Produces a synthesized risk-reward classification: `FAVORABLE`, `NEUTRAL`, `UNFAVORABLE`, or `CRITICAL_RISK`.

---

## Step 7: Portfolio Construction, Evaluation & Rebalancing

The Portfolio Agent (`backend/agents/portfolio/`) consumes risk-reward outputs to handle client capital:

### Scenario A: Portfolio Construction (New Allocation)
1. Receives client capital amount, candidate universe, and risk profile (`MAX_SHARPE`, `MIN_VOLATILITY`, `BALANCED`).
2. Solves the constrained SLSQP optimization problem across securities.
3. Enforces single-asset maximum caps (e.g. 40%), minimum position sizes (5%), sector exposure caps (50%), and a mandatory cash reserve (5%).
4. Translates target percentage weights into exact rupee allocations:
   $$\text{Allocated Capital}_i = w_i^{\text{target}} \times \text{Total Portfolio Value}$$

### Scenario B: Custom Portfolio Evaluation (Audit Existing Holdings)
1. Takes a client's existing holdings (symbols and weights or values).
2. Computes historical CAGR, realized volatility, Sharpe ratio, Sortino ratio, and max drawdown over an identical window.
3. Runs Percentage Contribution to Risk (PCR) to highlight hidden risk concentration.
4. Accounts for cash buffers, which earn the daily risk-free rate ($R_f / 252$) and dampen portfolio drawdowns.

### Scenario C: Risk-Driven Rebalancing (Active Monitoring)
1. Compares current risk levels against prior assessments for every holding.
2. Identifies deteriorating assets (e.g., rising volatility, spike in downside beta, or fundamental downgrade).
3. Fiduciary rule execution:
   * Healthy holdings are maintained (`[HOLD]`).
   * Critical risk assets are exited or reduced.
   * Liquidated capital is routed directly to the cash buffer to preserve principal until favorable opportunities arise.
4. Reconciles trade execution notionals so target values and trade orders match exactly.
