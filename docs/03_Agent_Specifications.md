# DynamiVest Agent Specifications

This document defines the roles, inputs, internal engines, outputs, and fiduciary rules for each autonomous agent in DynamiVest.

---

## Architecture Overview

DynamiVest is organized into specialized intelligence agents coordinated through a shared evidence store:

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
                       ├── Portfolio Construction
                       ├── Portfolio Evaluation
                       └── Risk-Driven Rebalancing
```

---

## 1. Fundamental Analysis Agent

### Role
Analyzes company balance sheets, income statements, cash flow statements, and financial ratios to determine underlying business quality and financial stability.

### Inputs
* Historical annual and quarterly financial filings.
* Market capitalization and valuation multiples.
* Peer group financials within the same industry.

### Internal Engines
* **Statement Analyzer**: Normalizes differing accounting line items across fiscal years.
* **Scorecard Engine**: Evaluates companies across 5 fundamental pillars:
  1. *Growth*: Revenue, EBITDA, and EPS trends over 3 to 5 years.
  2. *Profitability*: Operating margin, return on equity (ROE), return on capital employed (ROCE).
  3. *Solvency*: Debt-to-equity ratio, interest coverage ratio, liquidity ratios.
  4. *Earnings Quality*: Cash flow generation compared to reported accounting net income.
  5. *Valuation*: Relative valuation against historical averages and industry peers.
* **Forensic Accounting Analyzer**: Screens for aggressive revenue recognition or earnings manipulation indicators.
* **Cash Flow Bridge**: Verifies whether reported accounting profits successfully turn into free cash flow.

### Outputs
* `FundamentalAnalysisReport`: Pillar scores (0 to 100), overall fundamental score, solvency assessment, and red flag warnings.

---

## 2. Technical Analysis Agent

### Role
Analyzes historical price action, market structure, trend momentum, and multi-timeframe volatility.

### Inputs
* Daily and 4-hour OHLCV price histories from primary market feeds.
* Benchmark index price history for relative strength calculations.

### Internal Engines
* **Deterministic Analyzer**: Calculates RSI, MACD, Moving Average ribbons (20, 50, 200 EMA/SMA), Bollinger Bands, and Average True Range (ATR).
* **Market Structure Engine**: Identifies swing highs, swing lows, key support and resistance zones, and break-of-structure events.
* **Baseline Price Forecaster**: GBM statistical baseline producing a median path and 10th to 90th percentile fan. Labelled as heuristic.
* **Forecast Evaluator & Calibrator**: Continuously checks previous technical forecasts against actual subsequent price outcomes to prevent overconfidence.

### Outputs
* `TechnicalAnalysisReport`: Trend state (Bullish, Bearish, Consolidating), key support/resistance levels, momentum score, and confidence level.

---

## 3. News & Catalyst Intelligence Agent

### Role
Monitors financial news, corporate announcements, and regulatory events to evaluate short-term and medium-term impacts on securities.

### Inputs
* Ingested news headlines and article text from verified market news sources.
* Corporate disclosure filings and exchange notices.

### Internal Engines
* **Entity Resolver**: Accurately maps news articles to specific companies and industries.
* **Catalyst Engine**: Classifies news events into structural categories (Earnings, Regulatory, Contracts, Management, Macro) and estimates half-life decay.
* **Event Study Engine**: Compares current events against historical analogues to gauge typical market reaction magnitude.

### Outputs
* `NewsIntelligenceReport`: Catalyst direction (Positive, Negative, Neutral), impact magnitude, estimated duration, and credibility score.

---

## 4. Market Intelligence & Sentiment Agent

### Role
Evaluates broad macroeconomic conditions, market-wide liquidity, volatility regimes, and sector rotation cycles.

### Inputs
* Benchmark index prices (NIFTY 50, NIFTY Next 50, Sectoral indices).
* India VIX (volatility index).
* Sovereign risk-free rate yield curves (91D T-Bill, 10-year G-Sec).
* Advance-Decline market breadth statistics.

### Internal Engines
* **Regime Engine**: Classifies the current macro regime into one of four states:
  * `BULLISH_EXPANSION`: Low volatility, strong breadth, supportive liquidity.
  * `BEARISH_CONTRACTION`: High volatility, deteriorating breadth, rising spreads.
  * `CONSOLIDATION`: Range-bound markets with mixed sectoral momentum.
  * `TURBULENT`: Sudden volatility spikes or liquidity shocks.
* **Sector Rotation Engine**: Maps sectors across the four business cycle quadrants: Leading, Weakening, Lagging, or Improving.
* **Cross-Asset Spillover**: Detects macro pressure from currency fluctuations and bond yield shifts.

### Outputs
* `MarketSentimentReport`: Regime classification, India VIX trend, leading and lagging sectors, and overall market environment risk score.

---

## 5. Risk & Reward Assessment Agent

### Role
Synthesizes the findings of Fundamental, Technical, News, and Market Intelligence agents into definitive risk and expected return figures for each security.

### Inputs
* Analysis snapshots from the four specialist agents via the Evidence Store.
* Sovereign risk-free rate for the requested evaluation date.
* 252-day historical price return series for securities and benchmarks.

### Internal Engines
* **Risk Engine**:
  * Realized and forecast annualized volatility.
  * Systematic beta ($\beta$) against the market benchmark.
  * Downside deviation and semi-variance.
  * 1-day 95% Value at Risk (VaR) and Conditional VaR (CVaR).
  * Historical maximum drawdown.
* **Return Engine**:
  * Multi-factor expected annual return incorporating fundamental earnings growth, dividend yield, valuation reversion, and technical momentum.
  * Expected alpha over the benchmark.
* **Synthesis Engine**:
  * Calculates the Expected Sharpe Ratio:
    $$E[SR] = \frac{E[R] - R_f}{\sigma}$$
  * Assigns overall risk-reward classification: `FAVORABLE`, `NEUTRAL`, `UNFAVORABLE`, or `CRITICAL_RISK`.

### Outputs
* `RiskRewardReport`: Quantitative risk metrics, expected returns, risk-adjusted score, and conviction level.

---

## 6. Portfolio Construction & Rebalancing Agent

### Role
Constructs optimal portfolios, evaluates client portfolios, detects changes in holding risk, and calculates exact trade rebalancing orders.

### Sub-Services
1. **Portfolio Construction Service**:
   * Uses an SLSQP optimization engine to build efficient portfolios.
   * Supports objectives: `MAX_SHARPE` (Tangency portfolio), `MIN_VOLATILITY`, `BALANCED`, `EQUAL_WEIGHT`.
   * Enforces portfolio guardrails:
     * Minimum position weight (e.g., 5%).
     * Maximum single-stock weight (e.g., 35% - 40%).
     * Maximum sector concentration (e.g., 50%).
     * Mandatory cash liquidity buffer (e.g., 5%).

2. **Portfolio Evaluation Service**:
   * Evaluates any client portfolio over an identical historical observation window.
   * Calculates realized CAGR, annualized volatility, Sharpe ratio, Sortino ratio, and maximum drawdown.
   * Computes Percentage Contribution to Risk (PCR) to reveal concentration hotspots.
   * Computes Effective Number of Constituents (ENC) to verify true diversification.
   * Credits uninvested cash with daily risk-free interest ($R_f / 252$) as a downside cushion.

3. **Risk-Driven Rebalance Service**:
   * Compares the latest risk assessment against previous assessments for each holding.
   * Detects meaningful risk increases in volatility, beta, drawdown, or fundamental scores.
   * Generates actionable candidates per asset: `MAINTAIN`, `REDUCE`, `EXIT`, `INCREASE`.
   * Reconciles trade execution notionals so target weights exactly match target values:
     $$\text{Target Value} = w_i^{\text{target}} \times \text{Total Portfolio Value}$$
     $$\text{Trade Notional} = \text{Target Value} - \text{Current Value}$$

### Fiduciary Rules
* **No Forced Churning**: Healthy holdings with benign or moderate risk are maintained (`[HOLD]`). The agent does not sell good holdings merely to buy new stocks.
* **Capital Preservation in Weak Markets**: When risk increases or broad market conditions are unfavorable, liquidated capital moves into the cash buffer to preserve principal.
* **Zero Emojis**: All recommendations use clean, formal tags (`[BUY]`, `[SELL]`, `[HOLD]`, `[BUFFERED]`).
* **Exact Accounting**: Total portfolio value equals the sum of all security market values plus cash at all times, with zero unexplained residual discrepancy.
