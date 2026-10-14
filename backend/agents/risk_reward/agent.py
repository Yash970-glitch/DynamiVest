"""
Risk & Reward Agent - Master Orchestrator

Consumes evidence from the four specialist agents (Fundamental, Technical, News,
and Market Intelligence) via AgentEvidenceStore, integrates official RBI 10Y G-Sec
yields, executes quantitative risk, return hurdle, and alpha engines, detects cross-signal
divergences, and identifies superior peer risk-adjusted opportunities.

Strict Guardrail:
Produces structured quantitative risk-return evaluations.
Does NOT make final Buy/Sell/Hold or portfolio allocation decisions.
"""

import logging
from datetime import date, datetime
from typing import Dict, Any, List, Optional
import pandas as pd
import numpy as np

from backend.database.connection import get_connection
from backend.agents.common.evidence_store import AgentEvidenceStore
from backend.agents.common.data_availability import DataAvailabilityService
from backend.agents.common.data_request_manager import DataRequestManager
from backend.providers.rbi.gsec_client import RBIGSecClient
from backend.agents.common.point_in_time import effective_as_of, financials_available_sql
from backend.agents.common.sector_index_map import map_sector_to_index
from backend.agents.common.symbol_resolver import resolve_company

from backend.agents.risk_reward.schema import (
    RiskFreeRateReference,
    RiskRewardReport,
)
from backend.agents.risk_reward.risk_engine import RiskEngine
from backend.agents.risk_reward.return_engine import ReturnEngine
from backend.agents.risk_reward.synthesis_engine import SynthesisEngine

logger = logging.getLogger(__name__)


class RiskRewardAgent:
    """Master quantitative Risk & Reward Assessment Agent."""

    def __init__(self, connection=None, auto_orchestrate: bool = True):
        self._external_conn = connection is not None
        self.connection = connection or get_connection()
        self.auto_orchestrate = auto_orchestrate
        self.evidence_store = AgentEvidenceStore(connection=self.connection)
        self.avail_service = DataAvailabilityService(connection=self.connection)
        self.request_mgr = DataRequestManager(connection=self.connection)
        self.gsec_client = RBIGSecClient()

        self.risk_engine = RiskEngine()
        self.return_engine = ReturnEngine()
        self.synthesis_engine = SynthesisEngine()

    def _ensure_connection(self):
        if self.connection is None or getattr(self.connection, "closed", 0) != 0:
            self.connection = get_connection()

    def analyze(
        self,
        symbol: str,
        as_of_date: Optional[date] = None,
        force_evidence_refresh: bool = False,
        auto_orchestrate: Optional[bool] = None,
    ) -> Optional[RiskRewardReport]:
        """
        Executes end-to-end Risk & Reward assessment for a given security.
        """
        self._ensure_connection()
        clean_sym = symbol.strip().upper()
        pit_date = effective_as_of(as_of_date)

        cursor = self.connection.cursor()
        try:
            # 1. Resolve Company Details
            resolved = resolve_company(self.connection, clean_sym)
            if resolved is None:
                logger.warning("Company '%s' not found in database.", clean_sym)
                return None

            company_id, resolved_sym, company_name = resolved.company_id, resolved.symbol, resolved.company_name
            sector_name = resolved.sector_name or "General"

            # 2. Fetch Multi-Agent Evidence Bundle from Evidence Store (<10ms lookup)
            bundle = self.evidence_store.get_latest_bundle(
                entity_id=resolved_sym,
                agents=["FUNDAMENTAL", "TECHNICAL", "NEWS", "MARKET_INTELLIGENCE"],
                max_age_days=10 if not force_evidence_refresh else 0,
                as_of_date=as_of_date,
            )

            # Auto-Orchestration: Trigger missing specialist evidence on-demand if enabled
            should_orchestrate = self.auto_orchestrate if auto_orchestrate is None else auto_orchestrate
            if should_orchestrate:
                bundle = self._orchestrate_missing_specialist_evidence(
                    symbol=resolved_sym,
                    bundle=bundle,
                    as_of_date=as_of_date,
                )

            fund_ev = bundle.get("FUNDAMENTAL", {}).get("structured_output") if bundle.get("FUNDAMENTAL") else None
            tech_ev = bundle.get("TECHNICAL", {}).get("structured_output") if bundle.get("TECHNICAL") else None
            news_ev = bundle.get("NEWS", {}).get("structured_output") if bundle.get("NEWS") else None
            market_ev = bundle.get("MARKET_INTELLIGENCE", {}).get("structured_output") if bundle.get("MARKET_INTELLIGENCE") else None

            # 3. Load Stock Price History
            cursor.execute(
                """
                SELECT candle_datetime, open_price, high_price, low_price, close_price, volume
                FROM price_history_clean
                WHERE company_id = %s AND timeframe = '1d'
                  AND (candle_datetime AT TIME ZONE 'Asia/Kolkata')::date <= %s
                ORDER BY candle_datetime ASC;
                """,
                (company_id, pit_date),
            )
            price_rows = cursor.fetchall()
            if not price_rows or len(price_rows) < 20:
                logger.warning("Insufficient price history for %s (%d rows).", resolved_sym, len(price_rows))
                return None

            df_prices = pd.DataFrame(
                price_rows,
                columns=["candle_datetime", "open_price", "high_price", "low_price", "close_price", "volume"],
            )

            latest_price_date = pd.to_datetime(df_prices["candle_datetime"].iloc[-1]).date()

            # 4. Load NIFTY 50 & Sector Benchmark Prices from index_price_history
            cursor.execute(
                """
                SELECT p.candle_datetime, p.close_price
                FROM index_price_history p
                JOIN market_indexes i ON p.index_id = i.index_id
                WHERE i.index_symbol IN ('NIF50', 'NIFTY50', 'NIFTY 50')
                  AND (p.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date <= %s
                ORDER BY p.candle_datetime ASC;
                """,
                (pit_date,),
            )
            bench_rows = cursor.fetchall()
            df_bench = pd.DataFrame(bench_rows, columns=["candle_datetime", "close_price"]) if bench_rows else None

            # Sector index lookup
            sec_symbol = map_sector_to_index(sector_name)
            df_sector = None
            if sec_symbol:
                cursor.execute(
                    """
                    SELECT p.candle_datetime, p.close_price
                    FROM index_price_history p
                    JOIN market_indexes i ON p.index_id = i.index_id
                    WHERE i.index_symbol = %s
                      AND (p.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date <= %s
                    ORDER BY p.candle_datetime ASC;
                    """,
                    (sec_symbol, pit_date),
                )
                sec_rows = cursor.fetchall()
                if sec_rows:
                    df_sector = pd.DataFrame(sec_rows, columns=["candle_datetime", "close_price"])

            # 5. Retrieve Empirical Risk-Free Rate (RBI 10Y G-Sec)
            rf_decimal = self.gsec_client.get_rate_for_date(latest_price_date, conn=self.connection)
            rf_pct = float(rf_decimal) if rf_decimal is not None else 7.14
            rf_ref = RiskFreeRateReference(
                rate_percent=round(rf_pct, 4),
                as_of_date=latest_price_date,
                source="RBI_WSS",
            )

            # 6. Execute Quantitative Risk Engine
            historical_risk = self.risk_engine.compute_historical_risk(
                df_prices=df_prices,
                df_benchmark=df_bench,
                df_sector=df_sector,
                risk_free_rate_pct=rf_pct,
            )
            risk_profile = self.risk_engine.evaluate_risk_profile(
                historical_metrics=historical_risk,
                fundamental_evidence=fund_ev,
                technical_evidence=tech_ev,
                news_evidence=news_ev,
                market_evidence=market_ev,
            )

            # 7. Execute Expected Return & Hurdle Engine
            hurdle = self.return_engine.compute_required_hurdle(
                risk_free_rate_pct=rf_pct,
                beta=historical_risk.beta_nifty50,
                risk_profile=risk_profile,
            )
            multi_horizon = self.return_engine.compute_multi_horizon_expected_return(
                technical_evidence=tech_ev,
                fundamental_evidence=fund_ev,
                news_evidence=news_ev,
                market_evidence=market_ev,
                historical_metrics=historical_risk,
                risk_free_rate_pct=rf_pct,
            )
            alpha_assessment = self.return_engine.evaluate_alpha(
                multi_horizon=multi_horizon,
                hurdle=hurdle,
                historical_metrics=historical_risk,
                df_prices=df_prices,
                df_benchmark=df_bench,
            )
            risk_adjusted_metrics = self.return_engine.compute_risk_adjusted_metrics(
                multi_horizon=multi_horizon,
                historical_metrics=historical_risk,
                risk_profile=risk_profile,
                hurdle=hurdle,
                df_prices=df_prices,
                df_benchmark=df_bench,
            )

            # 8. Execute Synthesis & Divergence Engine
            signal_alignment = self.synthesis_engine.evaluate_signal_alignment(
                fundamental_evidence=fund_ev,
                technical_evidence=tech_ev,
                news_evidence=news_ev,
                market_evidence=market_ev,
            )
            scenarios = self.synthesis_engine.generate_scenarios(
                multi_horizon=multi_horizon,
                historical_metrics=historical_risk,
                risk_profile=risk_profile,
                signal_alignment=signal_alignment,
            )
            attractiveness = self.synthesis_engine.evaluate_standalone_attractiveness(
                alpha_assessment=alpha_assessment,
                risk_adjusted_metrics=risk_adjusted_metrics,
                risk_profile=risk_profile,
            )

            # 9. Scan Peer Opportunities (Same Sector Alternatives with Equal/Superior Risk-Reward)
            # Peers and the current stock are compared on the same basis
            # (Rf + ROE spread + volatility penalty), never on two different formulas.
            peer_records = self._fetch_sector_peer_metrics(
                cursor, company_id, sector_name, pit_date, rf_pct, df_bench
            )
            current_comparable_er = self.return_engine.comparable_long_term_return(
                roe=self.return_engine.extract_roe(fund_ev),
                health_score=None,
                risk_free_rate_pct=rf_pct,
                volatility_252d=historical_risk.volatility_252d,
            )
            superior_alternatives = self.synthesis_engine.find_superior_opportunities(
                current_symbol=resolved_sym,
                current_sector=sector_name,
                current_er=current_comparable_er,
                current_beta=historical_risk.beta_nifty50,
                current_vol=historical_risk.volatility_252d,
                current_sortino=round((current_comparable_er - rf_pct) / max(historical_risk.downside_deviation, 1.0), 2),
                peer_records=peer_records,
            )

            # 10. Compile Warnings and Evidence References
            warnings: List[str] = []
            if not fund_ev:
                warnings.append("Fundamental specialist evidence not cached; using statistical drift model.")
            if not tech_ev:
                warnings.append("Technical specialist evidence not cached; using baseline momentum model.")
            if not news_ev:
                warnings.append("News catalyst stream not active for security; event adjustment omitted.")
            if not market_ev:
                warnings.append("Market regime evidence unavailable; market contribution set to zero.")
            if sec_symbol is None or df_sector is None:
                warnings.append(f"No sector index mapped for '{sector_name}'; sector beta omitted.")
            warnings.append("Expected returns and scenario probabilities are heuristic and not validated out-of-sample.")

            evidence_refs = {
                "fundamental_analysis_id": (bundle.get("FUNDAMENTAL") or {}).get("analysis_id"),
                "technical_analysis_id": (bundle.get("TECHNICAL") or {}).get("analysis_id"),
                "news_analysis_id": (bundle.get("NEWS") or {}).get("analysis_id"),
                "market_analysis_id": (bundle.get("MARKET_INTELLIGENCE") or {}).get("analysis_id"),
                "sector_index": sec_symbol,
                "price_history_candles": len(df_prices),
                "rbi_gsec_rate": rf_pct,
            }

            # Overall Confidence Score
            f_conf = fund_ev.get("scorecard", {}).get("overall_fundamental_score", 70.0) / 100.0 if fund_ev else 0.60
            t_conf = tech_ev.get("price_forecast", {}).get("uncertainty_score", 0.40) if tech_ev else 0.40
            t_conf_inv = 1.0 - t_conf
            conf_score = round(float(np.clip((f_conf * 0.4 + t_conf_inv * 0.4 + 0.20), 0.50, 0.95)), 2)

            # 11. Assemble Master Report
            report = RiskRewardReport(
                symbol=resolved_sym,
                company_name=company_name,
                company_id=company_id,
                sector_name=sector_name,
                assessment_timestamp=datetime.now(),
                data_as_of=latest_price_date,
                risk_free_rate_ref=rf_ref,
                risk_profile=risk_profile,
                historical_risk=historical_risk,
                required_return=hurdle,
                expected_return=multi_horizon,
                alpha_assessment=alpha_assessment,
                risk_adjusted_metrics=risk_adjusted_metrics,
                scenarios=scenarios,
                signal_alignment=signal_alignment,
                standalone_attractiveness=attractiveness,
                superior_alternatives=superior_alternatives,
                confidence_score=conf_score,
                evidence_references=evidence_refs,
                warnings=warnings,
            )

            # 12. Persist Machine-Readable Snapshot to AgentEvidenceStore
            try:
                self.evidence_store.save_analysis(
                    entity_id=resolved_sym,
                    agent_type="RISK_REWARD",
                    structured_output=report.to_dict(),
                    data_as_of=latest_price_date,
                    company_id=company_id,
                    entity_type="COMPANY",
                    agent_version="1.0",
                    confidence_score=conf_score,
                    input_lineage=evidence_refs,
                    pit_as_of=as_of_date,
                )
            except Exception as ex:
                logger.warning("Failed persisting Risk & Reward report to evidence store: %s", ex)

            return report

        finally:
            cursor.close()

    def _orchestrate_missing_specialist_evidence(
        self,
        symbol: str,
        bundle: Dict[str, Any],
        as_of_date: Optional[date] = None,
    ) -> Dict[str, Any]:
        """
        Detects missing or stale specialist evidence.
        Creates deduplicated requests through DataRequestManager, executes the
        missing specialist agent, and refreshes the evidence bundle from AgentEvidenceStore.
        """
        agents_to_run = []
        if not bundle.get("FUNDAMENTAL"):
            agents_to_run.append("FUNDAMENTAL")
        if not bundle.get("TECHNICAL"):
            agents_to_run.append("TECHNICAL")
        if not bundle.get("NEWS"):
            agents_to_run.append("NEWS")
        if not bundle.get("MARKET_INTELLIGENCE"):
            agents_to_run.append("MARKET_INTELLIGENCE")

        if not agents_to_run:
            return bundle

        logger.info("Auto-orchestrating missing specialist evidence for %s: %s", symbol, agents_to_run)

        for agent_name in agents_to_run:
            # 1. Register / join deduplicated request in DataRequestManager
            req = self.request_mgr.request_data(
                requester_agent="RISK_REWARD",
                entity_id=symbol if agent_name != "MARKET_INTELLIGENCE" else "MARKET",
                dataset=f"agent_analysis_{agent_name.lower()}",
                entity_type="COMPANY" if agent_name != "MARKET_INTELLIGENCE" else "MARKET",
                reason=f"Risk & Reward Auto-Orchestration required {agent_name} evidence",
            )

            # 2. Execute the specialist agent
            try:
                if agent_name == "FUNDAMENTAL":
                    from backend.agents.fundamental.agent import FundamentalAnalysisAgent
                    f_agent = FundamentalAnalysisAgent(connection=self.connection)
                    f_agent.analyze(symbol=symbol, as_of_date=as_of_date)
                elif agent_name == "TECHNICAL":
                    from backend.agents.technical.agent import TechnicalAnalysisAgent
                    t_agent = TechnicalAnalysisAgent(connection=self.connection)
                    t_agent.analyze(symbol=symbol, as_of_date=as_of_date)
                elif agent_name == "NEWS":
                    from backend.agents.news.service import NewsIntelligenceService
                    n_service = NewsIntelligenceService()
                    n_service.get_company_news(symbol=symbol, as_of_date=as_of_date)
                elif agent_name == "MARKET_INTELLIGENCE":
                    from backend.agents.market_sentiment.agent import MarketSentimentAgent
                    m_agent = MarketSentimentAgent()
                    m_agent.run_analysis(as_of_date=as_of_date)

                # Mark request completed
                cursor = self.connection.cursor()
                cursor.execute(
                    "UPDATE data_requests SET status = 'COMPLETED', updated_at = CURRENT_TIMESTAMP WHERE request_id = %s",
                    (req.request_id,),
                )
                self.connection.commit()
                cursor.close()
            except Exception as ex:
                logger.warning("Auto-orchestration for agent %s failed: %s", agent_name, ex)
                try:
                    cursor = self.connection.cursor()
                    cursor.execute(
                        "UPDATE data_requests SET status = 'FAILED', error_message = %s, updated_at = CURRENT_TIMESTAMP WHERE request_id = %s",
                        (str(ex), req.request_id),
                    )
                    self.connection.commit()
                    cursor.close()
                except Exception:
                    pass

        # 3. Re-fetch updated bundle from Evidence Store
        return self.evidence_store.get_latest_bundle(
            entity_id=symbol,
            agents=["FUNDAMENTAL", "TECHNICAL", "NEWS", "MARKET_INTELLIGENCE"],
            max_age_days=10,
            as_of_date=as_of_date,
        )

    def _fetch_sector_peer_metrics(
        self,
        cursor,
        exclude_company_id: int,
        sector_name: str,
        pit_date: date,
        rf_pct: float,
        df_bench: Optional[pd.DataFrame],
    ) -> List[Dict[str, Any]]:
        """
        Comparable metrics for sector peers, point-in-time: ROE from the latest
        filed annual statement, beta and volatility from the trailing 252 sessions.
        """
        try:
            cursor.execute(
                """
                SELECT c.company_id, c.symbol, c.company_name, ff.roe
                FROM companies c
                JOIN sectors s ON c.sector_id = s.sector_id
                LEFT JOIN LATERAL (
                    SELECT roe
                    FROM fundamental_features
                    WHERE company_id = c.company_id AND period_type = 'annual' AND {avail}
                    ORDER BY period_end_date DESC LIMIT 1
                ) ff ON true
                WHERE c.company_id != %s AND s.sector_name = %s
                ORDER BY c.symbol
                LIMIT 15;
                """.format(avail=financials_available_sql("period_end_date")),
                (pit_date, exclude_company_id, sector_name),
            )
            rows = cursor.fetchall()
            peers = []
            for peer_id, p_sym, p_name, p_roe in rows:
                cursor.execute(
                    """
                    SELECT candle_datetime, close_price, volume
                    FROM price_history_clean
                    WHERE company_id = %s AND timeframe = '1d'
                      AND (candle_datetime AT TIME ZONE 'Asia/Kolkata')::date <= %s
                    ORDER BY candle_datetime DESC
                    LIMIT 253;
                    """,
                    (peer_id, pit_date),
                )
                prows = cursor.fetchall()
                if len(prows) < 60:
                    continue
                df_p = pd.DataFrame(prows[::-1], columns=["candle_datetime", "close_price", "volume"])
                try:
                    hm = self.risk_engine.compute_historical_risk(
                        df_prices=df_p, df_benchmark=df_bench, risk_free_rate_pct=rf_pct
                    )
                except Exception:
                    continue
                roe = float(p_roe) if p_roe is not None else None
                er_est = self.return_engine.comparable_long_term_return(
                    roe=roe, health_score=None, risk_free_rate_pct=rf_pct, volatility_252d=hm.volatility_252d
                )
                sortino_est = round((er_est - rf_pct) / max(hm.downside_deviation, 1.0), 2)
                peers.append({
                    "symbol": p_sym,
                    "company_name": p_name,
                    "sector_name": sector_name,
                    "expected_return_12m": er_est,
                    "beta": hm.beta_nifty50,
                    "volatility": hm.volatility_252d,
                    "sortino_ratio": sortino_est,
                })
            return peers
        except Exception as e:
            logger.debug("Failed fetching sector peer metrics: %s", e)
            self.connection.rollback()
            return []

    def close(self):
        if not self._external_conn and self.connection:
            self.connection.close()

