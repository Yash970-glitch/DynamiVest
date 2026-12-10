# DynamiVest Agent Specifications

This guide explains what each agent in DynamiVest does, what data it reads, and what it produces—in simple terms.

---

## How the Agents Fit Together

Four **specialist agents** study different aspects of the market and companies. Their outputs are saved in PostgreSQL (`agent_analyses`), combined by the **Risk & Reward Agent**, and finally used by the **Portfolio Agent** to build or rebalance portfolios.

```
[ Fundamental ]   [ Technical ]   [ News & Sentiment ]   [ Market Sentiment ]
       │                │                  │                      │
       └────────────────┴──────────────────┴──────────────────────┘
                                     │
                                     ▼
                       [ Shared Evidence Store ]
                                     │
                                     ▼
                          [ Risk & Reward Agent ]
                                     │
                                     ▼
                 [ Portfolio Construction & Rebalancing ]
```

---

## 1. Fundamental Analysis Agent (`backend/agents/fundamental/`)
- **Job:** Judges the financial health, profitability, cash conversion, forensics, and valuation of a company.
- **Reads:** Annual and quarterly income statements, balance sheets, cash flows, `fundamental_features`, and peer group metrics.
- **Produces:**
  - A 5-pillar scorecard (0–100): Profitability, Growth, Solvency, Cash-Flow Quality, and Valuation Appeal.
  - Forensic checks (Piotroski F-Score, cash-flow vs net-profit reconciliation, DuPont breakdown).
  - Plain-English research report with thesis points, risks, and industry peer ranking.
- **Point-in-time rule:** Financial statements only become visible on their `result_date` (or period end + 60 days annual / + 45 days quarterly).

---

## 2. Technical Analysis Agent (`backend/agents/technical/`)
- **Job:** Studies price trends, momentum, support/resistance levels, past pattern matches, and produces a 21-day forecast interval.
- **Reads:** Clean daily prices (`price_history_clean`), `technical_features`, `fundamental_features` (for the ML ensemble), and `NIF500` / `INDVIX`.
- **Produces:**
  - Trend, momentum, volatility, and drawdown state.
  - Support & resistance zones from clustered swing highs and lows.
  - Similar historical setups (pattern analogs) and how the stock moved over the next 20 days.
  - **21-day ML Forecast (`xs-drift-v2`):** A Ridge + HistGradientBoosting ensemble trained walk-forward on 38 point-in-time technical and fundamental features. Its 10th–90th percentile interval achieved **80.1% empirical coverage** on holdout; its relative ranking IC is **0.081** (`t = 3.80`), while overall single-stock direction accuracy (`48.7%` holdout / `51.6%` full period) means the interval should be treated as context rather than a stand-alone trade signal.

---

## 3. News & Sentiment Agent (`backend/agents/news/`)
- **Job:** Collects, deduplicates, and scores company news and exchange filings, and measures how prices actually reacted to similar past events.
- **Reads:** `news_items` (NSE announcements, Google News, Economic Times, Moneycontrol, Marketaux, GDELT), `news_item_scores` (`lexicon_v1`), and `news_event_returns`.
- **Produces:**
  - Net financial impact score (`-100` to `+100`), dominant direction, and key driver bullets (`impact_reasons`).
  - Deduplicated multi-source story clusters weighted by recency (7-day half-life) and source reliability.
  - Historical event study (`CAR [0,1]`, `[0,5]`, `[0,20]` vs `NIF500`) and relative behaviour vs NIFTY 50 and sector index.
- **Honesty note:** Because headline sentiment alone shows ~50.5% short-term direction agreement (`0.018` Spearman correlation), the UI surfaces actionable catalysts and News-vs-Price alignment as decision context rather than automated buy/sell rules.

---

## 4. Market Sentiment Agent (`backend/agents/market_sentiment/`)
- **Job:** Measures overall market health and identifies which sectors and macro drivers are leading or creating stress.
- **Reads:** Index prices (`NIF500`, `NIF50`, `INDVIX`, sector indices), commodities/FX (`GOLD`, `SILVER`, `CRUDEOIL`, `COPPER`, `USDINR`), and market breadth features.
- **Produces:**
  - **Market Regime:** Health score (0–100) across Trend, Breadth, Volatility, and Macro Stress, plus regime transition probabilities.
  - **Sector Rotation (RRG):** Maps 11 sectors into Leading, Emerging, Weakening, or Lagging quadrants with 20-day forward win rates.
  - **Cross-Asset Spillovers & Historical Analogues:** Lead-lag correlations, shock transmitters/receivers, and matching past market environments.

---

## 5. Risk & Reward Agent (`backend/agents/risk_reward/`)
- **Job:** Combines all four specialist agents into one quantitative risk-and-return profile for a stock.
- **Reads:** Specialist outputs from `agent_analyses`, 252-day stock/benchmark returns, and RBI 10-year G-Sec yields (`risk_free_rates`).
- **Produces:**
  - **9-Factor Risk Decomposition (0–100):** Market, Systematic, Volatility, Downside, Drawdown, Liquidity, Fundamental, Technical, and Event risk.
  - **Tail & Efficiency Metrics:** Annualized volatility, Beta, Downside Beta, Max Drawdown, 1D 95%/99% VaR & CVaR, Sharpe, Sortino, Treynor, Calmar, and Omega ratios.
  - **CAPM Hurdle & Return Attribution:** Breaks down the heuristic 12M expected return (risk-free baseline + fundamental + technical + market + news − risk penalty) and Bull/Base/Bear scenarios.
  - **Signal Alignment:** Flags convergence or conflicts across the four specialists and lists superior peer alternatives.

---

## 6. Portfolio Construction & Rebalancing Agent (`backend/agents/portfolio/`)
- **Job:** Turns individual stock assessments into diversified portfolios, audits existing holdings, and protects capital when risk rises.
- **Modes:**
  1. **Construction:** Solves constrained SLSQP optimization (`MAX_SHARPE`, `MIN_VOLATILITY`, `RISK_PARITY`, `EQUAL_WEIGHT`) respecting min/max stock weights, sector caps, and a mandatory cash buffer.
  2. **Evaluation:** Measures historical CAGR, volatility, tracking error, information ratio, VaR/CVaR, and Percentage Contribution to Risk (`PCR`) per holding.
  3. **Risk-Driven Rebalancing:** Compares current vs baseline volatility, downside beta, and PCR; preserves healthy positions (`MAINTAIN`/`HOLD`), moves high-risk holdings into the interest-earning cash buffer (`Rf / 252`) without unnecessary churning, and generates INR trade tickets with **₹0.00 accounting discrepancy**.

---

## 7. Grounded Explainer Agent (`backend/agents/explainer/`)
- **Job:** Writes plain-English answers and summaries using a local Ollama LLM (`qwen2.5:3b` by default) or deterministic fallback.
- **Guardrail:** Checks every sentence against cited facts from `agent_analyses` and drops any sentence containing unsupported numbers.
