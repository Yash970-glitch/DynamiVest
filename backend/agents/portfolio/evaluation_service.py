"""
Portfolio Evaluation Service

Audits existing or constructed portfolio holdings against the NIFTY 50 benchmark:
1. Realized return, volatility, Beta, and Tracking Error.
2. Risk-adjusted efficiency (Sharpe, Sortino, Calmar, Information Ratio).
3. Tail risk: 1D Historical VaR & CVaR (95% & 99%), Peak-to-Trough Drawdowns.
4. Diversification & Concentration (HHI, Effective Number of Assets).
5. Marginal & Percentage Contribution to Risk (PCR) per constituent.
6. Persists structured audit snapshots to AgentEvidenceStore.
"""

import logging
from datetime import date, datetime
from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd

from backend.database.connection import get_connection
from backend.agents.common.evidence_store import AgentEvidenceStore
from backend.providers.rbi.gsec_client import RBIGSecClient
from backend.agents.portfolio.schema import PortfolioEvaluationReport
from backend.agents.portfolio.evaluation_engine import EvaluationEngine

logger = logging.getLogger(__name__)


class PortfolioEvaluationService:
    """Service responsible for rigorous quantitative portfolio evaluation and auditing."""

    def __init__(self, connection=None, trading_days: int = 252):
        self._external_conn = connection is not None
        self.connection = connection or get_connection()
        self.evidence_store = AgentEvidenceStore(connection=self.connection)
        self.gsec_client = RBIGSecClient()
        self.eval_engine = EvaluationEngine(trading_days=trading_days)

    def _ensure_connection(self):
        if self.connection is None or getattr(self.connection, "closed", 0) != 0:
            self.connection = get_connection()

    def evaluate_portfolio(
        self,
        holdings: Dict[str, float],
        as_of_date: Optional[date] = None,
        portfolio_id: str = "CUSTOM_PORTFOLIO",
        benchmark_symbol: str = "NIFTY 50",
    ) -> PortfolioEvaluationReport:
        """
        Evaluates historical performance, risk attribution, and benchmark comparison for holdings.
        """
        self._ensure_connection()

        if not holdings:
            raise ValueError("Holdings dictionary must contain at least one security.")

        cursor = self.connection.cursor()
        try:
            # 1. Resolve Company and Sector Details for Holdings
            clean_holdings = {k.strip().upper(): float(v) for k, v in holdings.items() if float(v) > 0}
            symbols = list(clean_holdings.keys())

            cursor.execute(
                """
                SELECT c.company_id, c.symbol, c.company_name, COALESCE(s.sector_name, 'General')
                FROM companies c
                LEFT JOIN sectors s ON c.sector_id = s.sector_id
                WHERE UPPER(c.symbol) = ANY(%s)
                   OR REPLACE(UPPER(c.company_name), ' ', '') = ANY(%s);
                """,
                (symbols, symbols),
            )
            rows = cursor.fetchall()
            if not rows:
                raise ValueError(f"None of the portfolio symbols {symbols} found in companies database.")

            company_info = {}
            alias_to_sym = {}
            for r in rows:
                c_id, sym, name, sec = r
                info = {"company_id": c_id, "symbol": sym.upper(), "name": name, "sector": sec}
                company_info[sym.upper()] = info
                alias_to_sym[sym.upper()] = sym.upper()
                stripped_name = name.replace(" ", "").upper()
                alias_to_sym[stripped_name] = sym.upper()

            # Map holdings to canonical symbols
            remapped_holdings = {}
            for s, w in clean_holdings.items():
                if s in alias_to_sym:
                    can_sym = alias_to_sym[s]
                    remapped_holdings[can_sym] = remapped_holdings.get(can_sym, 0.0) + w

            valid_symbols = [s for s in remapped_holdings.keys() if s in company_info]
            if not valid_symbols:
                raise ValueError("No valid holdings with database records found.")

            # Re-normalize weights for valid symbols
            total_w = sum(remapped_holdings[s] for s in valid_symbols)
            weights = {s: remapped_holdings[s] / total_w for s in valid_symbols}
            sector_map = {s: company_info[s]["sector"] for s in valid_symbols}

            # 2. Pull Constituent Price History
            company_ids = [company_info[s]["company_id"] for s in valid_symbols]
            cursor.execute(
                """
                SELECT company_id, candle_datetime, close_price
                FROM price_history_clean
                WHERE company_id = ANY(%s) AND timeframe = '1d'
                ORDER BY candle_datetime ASC;
                """,
                (company_ids,),
            )
            price_rows = cursor.fetchall()
            if not price_rows:
                raise ValueError("No price history records found for portfolio holdings.")

            df_raw = pd.DataFrame(price_rows, columns=["company_id", "candle_datetime", "close_price"])
            df_raw["candle_datetime"] = pd.to_datetime(df_raw["candle_datetime"]).dt.date
            df_raw["close_price"] = df_raw["close_price"].astype(float)
            id_to_sym = {v["company_id"]: k for k, v in company_info.items()}
            df_raw["symbol"] = df_raw["company_id"].map(id_to_sym)

            # Filter as-of date
            if as_of_date is not None:
                as_of_d = as_of_date if isinstance(as_of_date, date) else pd.to_datetime(as_of_date).date()
                df_raw = df_raw[df_raw["candle_datetime"] <= as_of_d]

            df_piv = df_raw.pivot_table(index="candle_datetime", columns="symbol", values="close_price")
            df_piv = df_piv.tail(252)
            df_rets = df_piv.pct_change().dropna()

            eval_date = df_piv.index[-1] if not df_piv.empty else (as_of_date or date.today())

            # 3. Pull Benchmark Prices (NIFTY 50)
            cursor.execute(
                """
                SELECT p.candle_datetime, p.close_price
                FROM index_price_history p
                JOIN market_indexes i ON p.index_id = i.index_id
                WHERE i.index_symbol IN ('NIF50', 'NIFTY50', 'NIFTY 50') AND p.timeframe = '1d'
                ORDER BY p.candle_datetime ASC;
                """
            )
            bench_rows = cursor.fetchall()
            if bench_rows:
                df_bench_raw = pd.DataFrame(bench_rows, columns=["candle_datetime", "close_price"])
                df_bench_raw["candle_datetime"] = pd.to_datetime(df_bench_raw["candle_datetime"]).dt.date
                if as_of_date is not None:
                    as_of_d = as_of_date if isinstance(as_of_date, date) else pd.to_datetime(as_of_date).date()
                    df_bench_raw = df_bench_raw[df_bench_raw["candle_datetime"] <= as_of_d]
                df_bench_raw = df_bench_raw.set_index("candle_datetime").sort_index()
                # Deduplicate if duplicate dates exist
                df_bench_raw = df_bench_raw[~df_bench_raw.index.duplicated(keep="last")]
                series_bench_rets = df_bench_raw["close_price"].astype(float).pct_change().dropna()
            else:
                series_bench_rets = pd.Series(dtype=float)

            # 4. Query Empirical Risk-Free Rate
            rf_decimal = self.gsec_client.get_rate_for_date(eval_date, conn=self.connection)
            risk_free_rate = float(rf_decimal) if rf_decimal is not None else 7.14

            # 5. Execute Evaluation Engine
            report = self.eval_engine.evaluate(
                portfolio_id=portfolio_id,
                weights=weights,
                df_returns=df_rets,
                series_bench_returns=series_bench_rets,
                risk_free_rate_pct=risk_free_rate,
                sector_map=sector_map,
                as_of_date=eval_date,
                benchmark_symbol=benchmark_symbol,
            )

            # 6. Persist Machine-Readable Snapshot to AgentEvidenceStore
            try:
                self.evidence_store.save_analysis(
                    entity_id=portfolio_id,
                    agent_type="PORTFOLIO_EVALUATION",
                    structured_output=report.to_dict(),
                    data_as_of=eval_date,
                    company_id=None,
                    entity_type="PORTFOLIO",
                    agent_version="1.0",
                    confidence_score=0.95,
                    input_lineage={
                        "portfolio_id": portfolio_id,
                        "benchmark": benchmark_symbol,
                        "num_constituents": len(valid_symbols),
                        "sessions": report.observation_sessions,
                    },
                )
            except Exception as ex:
                logger.warning("Failed persisting Portfolio Evaluation snapshot to evidence store: %s", ex)

            return report

        finally:
            cursor.close()

    def close(self):
        """Closes resources and connections if owned."""
        if not self._external_conn and self.connection and getattr(self.connection, "closed", 0) == 0:
            self.connection.close()
