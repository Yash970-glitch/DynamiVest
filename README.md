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

## Running the API Server

Start the local FastAPI development server:

```bash
.venv/bin/uvicorn backend.api.main:app --host 0.0.0.0 --port 8000 --reload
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
Run all 84 automated unit and integration tests:

```bash
.venv/bin/python -m unittest discover tests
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
