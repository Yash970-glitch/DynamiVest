# DynamiVest API Contracts and Schemas

This document defines the structured Python dataclasses, models, and JSON payloads used for communication between system components in DynamiVest.

---

## 1. Evidence Store Contracts

### AnalysisSnapshot
Stores an agent's analytical findings for a given security and date.

```python
class AnalysisSnapshot:
    snapshot_id: int
    agent_name: str        # 'FUNDAMENTAL', 'TECHNICAL', 'NEWS', 'MARKET_INTELLIGENCE', 'RISK_REWARD'
    symbol: str            # Stock ticker symbol or 'MARKET'
    as_of_date: date       # Observation date (ensures point-in-time validity)
    evidence_json: dict    # Serialized agent-specific report
    created_at: datetime
```

---

## 2. Specialist Agent Contracts

### FundamentalAnalysisReport
Produced by `FundamentalAnalysisAgent`.

```python
class FundamentalPillarsScorecard:
    growth_score: float         # 0.0 to 100.0
    profitability_score: float  # 0.0 to 100.0
    solvency_score: float       # 0.0 to 100.0
    quality_score: float        # 0.0 to 100.0
    valuation_score: float      # 0.0 to 100.0
    overall_score: float        # Weighted average

class FundamentalAnalysisReport:
    symbol: str
    as_of_date: date
    pillars: FundamentalPillarsScorecard
    piotroski_f_score: int      # 0 to 9
    altman_z_score: float
    forensic_red_flags: list[str]
    summary_verdict: str        # 'STRONG', 'ADEQUATE', 'WEAK', 'DISTRESSED'
```

### TechnicalAnalysisReport
Produced by `TechnicalAnalysisAgent`.

```python
class TechnicalAnalysisReport:
    symbol: str
    as_of_date: date
    trend_state: str            # 'BULLISH', 'BEARISH', 'CONSOLIDATING'
    rsi_14: float
    macd_signal_state: str      # 'BULLISH_CROSSOVER', 'BEARISH_CROSSOVER', 'NEUTRAL'
    moving_average_alignment: str # 'BULLISH_ALIGNED', 'BEARISH_ALIGNED', 'MIXED'
    key_support: float
    key_resistance: float
    price_forecast: dict         # Baseline forecast with model_version and methodology
    overall_technical_score: float # 0.0 to 100.0
```

### NewsIntelligenceReport
Produced by `NewsIntelligenceAgent`.

```python
class CatalystItem:
    catalyst_type: str          # 'EARNINGS', 'CONTRACT', 'REGULATORY', 'MACRO'
    headline: str
    direction: str              # 'POSITIVE', 'NEGATIVE', 'NEUTRAL'
    estimated_impact_pct: float
    confidence_score: float     # 0.0 to 1.0
    decay_half_life_days: int

class NewsIntelligenceReport:
    symbol: str
    as_of_date: date
    sentiment_score: float      # -1.0 to +1.0
    active_catalysts: list[CatalystItem]
    aggregate_impact_score: float
```

### MarketSentimentReport
Produced by `MarketSentimentAgent`.

```python
class MarketSentimentReport:
    as_of_date: date
    regime_state: str           # 'BULLISH_EXPANSION', 'BEARISH_CONTRACTION', 'CONSOLIDATION', 'TURBULENT'
    india_vix: float
    market_breadth_ratio: float # Advance / Decline
    benchmark_trend_20d: float  # NIFTY 50 20-day return percentage
    risk_free_rate_91d: float   # Benchmark 91-day T-Bill annual yield
    market_environment_score: float # 0.0 to 100.0
```

---

## 3. Risk & Reward Contracts

### RiskRewardReport
Produced by `RiskRewardAgent`.

```python
class RiskMetrics:
    annualized_volatility: float
    downside_deviation: float
    systematic_beta: float
    var_95_1d: float            # 1-day 95% Value at Risk
    cvar_95_1d: float           # 1-day 95% Conditional VaR
    max_drawdown_252d: float

class ReturnMetrics:
    expected_annual_return: float
    expected_alpha: float
    dividend_yield_forecast: float
    earnings_growth_forecast: float

class RiskRewardReport:
    symbol: str
    as_of_date: date
    risk: RiskMetrics
    returns: ReturnMetrics
    expected_sharpe_ratio: float
    risk_reward_category: str   # 'FAVORABLE', 'NEUTRAL', 'UNFAVORABLE', 'CRITICAL_RISK'
    fiduciary_conviction: str   # 'HIGH', 'MEDIUM', 'LOW'
```

---

## 4. Portfolio Construction, Evaluation & Rebalancing Contracts

### Portfolio Construction
Requests and responses for building new allocations.

```python
class PortfolioConstraints:
    min_weight: float = 0.05
    max_weight: float = 0.40
    max_sector_weight: float = 0.50
    cash_buffer_weight: float = 0.05

class PortfolioConstructionRequest:
    candidate_symbols: list[str]
    total_capital: float        # In INR
    objective: str              # 'MAX_SHARPE', 'MIN_VOLATILITY', 'BALANCED'
    constraints: PortfolioConstraints
    as_of_date: date

class ConstructionAllocation:
    symbol: str
    target_weight: float        # Decimal (e.g. 0.35)
    allocated_value: float      # Rupee value (target_weight * total_capital)
    sector: str

class PortfolioConstructionReport:
    as_of_date: date
    total_capital: float
    allocations: list[ConstructionAllocation]
    cash_weight: float
    cash_value: float
    expected_portfolio_return: float
    expected_portfolio_volatility: float
    expected_portfolio_sharpe: float
```

### Portfolio Evaluation
Contract for evaluating existing portfolios over historical windows.

```python
class PortfolioEvaluationReport:
    as_of_date: date
    observation_days: int
    historical_annual_return: float
    cagr: float
    benchmark_cagr: float
    realized_volatility: float
    systematic_beta: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    var_95_1d: float
    cvar_95_1d: float
    effective_constituents: float # ENC diversification measure
    risk_attribution: dict[str, float] # Percentage Contribution to Risk (PCR) per symbol
```

### Risk-Driven Rebalancing
Contract for monitoring risk changes and generating reconciled trade orders.

```python
class RiskChangeAssessment:
    symbol: str
    prior_risk_category: str
    current_risk_category: str
    volatility_change: float
    beta_change: float
    risk_direction: str         # 'INCREASING', 'STABLE', 'DECREASING'
    fiduciary_severity: str     # 'CRITICAL', 'MODERATE', 'BENIGN'

class ActionCandidate:
    symbol: str
    recommended_action: str     # 'MAINTAIN', 'REDUCE', 'EXIT', 'INCREASE'
    target_weight: float
    rationale: str

class TradeAllocation:
    symbol: str
    current_weight: float
    target_weight: float
    current_value: float
    target_value: float
    trade_notional: float       # Positive = BUY, Negative = SELL, 0.0 = MAINTAIN
    trade_action: str           # '[BUY]', '[SELL]', '[HOLD]'

class PortfolioRebalanceReport:
    as_of_date: date
    total_portfolio_value: float
    action_candidates: list[ActionCandidate]
    trade_allocations: list[TradeAllocation]
    pre_rebalance_cash: float
    post_rebalance_cash: float
    total_buy_notional: float
    total_sell_notional: float
    estimated_transaction_costs: float
    accounting_reconciled: bool # True if buys, sells, costs, and cash balance to exactly 0.00 discrepancy
```

---

## 5. REST API Endpoints & Request/Response Envelopes

The FastAPI application (`backend/api/`) exposes standardized REST endpoints under `/api/v1/`.

### Standard Response Envelope
All API endpoints return responses in this consistent structure:

```json
{
  "success": true,
  "status": "COMPLETED",
  "message": "Analysis for TCS completed",
  "run_id": "52037dfe-f1cf-44d5-a375-1b3e4435467a",
  "as_of_date": "2026-08-28",
  "duration_seconds": 0.16,
  "execution_lineage": [
    {
      "agent_name": "FUNDAMENTAL",
      "status": "CACHED",
      "cache_hit": true,
      "duration_seconds": 0.0,
      "details": "Reused snapshot from 2026-10-08"
    },
    {
      "agent_name": "RISK_REWARD",
      "status": "COMPLETED",
      "cache_hit": false,
      "duration_seconds": 0.06,
      "details": "Classification: NEUTRAL"
    }
  ],
  "data": { ... },
  "warnings": [],
  "errors": []
}
```

### Endpoints Overview

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Service root and metadata |
| `GET` | `/docs` | Interactive Swagger UI documentation |
| `GET` | `/api/v1/health` | System and PostgreSQL connectivity health check |
| `POST` | `/api/v1/analysis/company` | Runs complete multi-agent analysis for a stock ticker |
| `GET` | `/api/v1/analysis/company/{symbol}` | Fetches or triggers security analysis |
| `POST` | `/api/v1/portfolio/construct` | Solves constrained optimal asset allocation |
| `POST` | `/api/v1/portfolio/evaluate` | Evaluates historical performance and PCR risk attribution |
| `POST` | `/api/v1/portfolio/rebalance` | Detects risk shifts and calculates reconciled trade orders |
| `GET` | `/api/v1/runs/{run_id}` | Retrieves past workflow execution by UUID |

