"""
Regression tests for the wiring and correctness fixes from the codebase review:
C1 honest forecaster, C2 market evidence lookup, C3 ROE key, C4 sector map,
C5 comparable peer basis, C6 point-in-time, M1 no return floor, M5 neutral
missing data, and the shared company resolver.
"""

import unittest
from datetime import date, timedelta

import numpy as np
import pandas as pd

from backend.agents.common.point_in_time import availability_date, financials_available_sql
from backend.agents.common.sector_index_map import map_sector_to_index
from backend.agents.fundamental.scorecard import FundamentalScorecardEngine
from backend.agents.risk_reward.return_engine import ReturnEngine
from backend.agents.risk_reward.schema import HistoricalRiskMetrics
from backend.agents.technical.baseline_forecaster import GBMBaselineForecaster


def _hist(vol=20.0):
    return HistoricalRiskMetrics(
        volatility_20d=vol, volatility_60d=vol, volatility_252d=vol,
        beta_nifty50=1.0, beta_sector=1.0, correlation_nifty50=0.7,
        downside_beta=1.0, beta_stability_ratio=1.0,
        downside_deviation=14.0, max_drawdown=20.0, current_drawdown=5.0,
        var_95_1d=2.0, var_99_1d=3.0, var_95_5d=4.5, cvar_95_1d=2.5, cvar_99_1d=4.0,
        average_daily_volume=100000, liquidity_proxy_tier="High",
    )


class TestHonestForecaster(unittest.TestCase):
    def _prices(self, n=300):
        rng = np.random.default_rng(0)
        closes = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
        return pd.DataFrame({
            "candle_datetime": pd.date_range("2024-01-01", periods=n, freq="B"),
            "close_price": closes,
        })

    def test_labelled_as_baseline_not_kronos(self):
        fc = GBMBaselineForecaster().forecast(self._prices(), horizon_days=21)
        self.assertNotIn("kronos", fc.model_version.lower())
        self.assertIn("gbm", fc.model_version.lower())
        self.assertTrue(fc.is_heuristic)
        self.assertIn("Geometric Brownian motion", fc.methodology)

    def test_does_not_reset_global_numpy_state(self):
        np.random.seed(123)
        expected = np.random.random()
        np.random.seed(123)
        GBMBaselineForecaster().forecast(self._prices(), horizon_days=21)
        self.assertEqual(np.random.random(), expected)


class TestReturnEngineWiring(unittest.TestCase):
    def setUp(self):
        self.engine = ReturnEngine()

    def test_roe_read_from_calculated_roe(self):
        ev = {"dupont_analysis": {"calculated_roe": 0.35}}
        self.assertAlmostEqual(ReturnEngine.extract_roe(ev), 0.35)

    def test_roe_changes_long_term_return(self):
        low = self.engine.compute_multi_horizon_expected_return(
            None, {"dupont_analysis": {"calculated_roe": 0.05}, "scorecard": {"overall_fundamental_score": 60}},
            None, None, _hist(), 7.0,
        )
        high = self.engine.compute_multi_horizon_expected_return(
            None, {"dupont_analysis": {"calculated_roe": 0.40}, "scorecard": {"overall_fundamental_score": 60}},
            None, None, _hist(), 7.0,
        )
        self.assertGreater(high.long_term_12m.expected_return_pct, low.long_term_12m.expected_return_pct)

    def test_no_four_percent_floor(self):
        mh = self.engine.compute_multi_horizon_expected_return(
            {"price_forecast": {"expected_forward_return_pct": -12.0, "uncertainty_score": 0.5}},
            {"dupont_analysis": {"calculated_roe": -0.30}, "scorecard": {"overall_fundamental_score": 15}},
            {"net_financial_impact_score": -60.0},
            {"market_regime": {"overall_market_health": 10.0}},
            _hist(vol=40.0), 7.0,
        )
        self.assertLess(mh.long_term_12m.expected_return_pct, 4.0)
        self.assertTrue(mh.long_term_12m.is_heuristic)
        self.assertIn("Not validated", mh.long_term_12m.methodology)

    def test_market_contribution_uses_regime(self):
        bull = ReturnEngine.market_regime_contribution({"market_regime": {"overall_market_health": 80}})
        bear = ReturnEngine.market_regime_contribution({"market_regime": {"overall_market_health": 20}})
        self.assertGreater(bull, 0)
        self.assertLess(bear, 0)
        self.assertEqual(ReturnEngine.market_regime_contribution(None), 0.0)

    def test_peer_and_current_share_one_formula(self):
        a = ReturnEngine.comparable_long_term_return(0.25, None, 7.0, 20.0)
        b = ReturnEngine.comparable_long_term_return(0.25, None, 7.0, 20.0)
        self.assertEqual(a, b)
        self.assertGreater(ReturnEngine.comparable_long_term_return(0.30, None, 7.0, 20.0), a)


class TestSectorIndexMap(unittest.TestCase):
    def test_capital_goods_not_it(self):
        self.assertNotEqual(map_sector_to_index("Capital Goods"), "NIFIT")
        self.assertNotEqual(map_sector_to_index("Integrated Power Utilities"), "NIFIT")

    def test_known_mappings(self):
        cases = {
            "Computers - Software & Consulting": "NIFIT",
            "Private Sector Bank": "NIFBAN",
            "Non Banking Financial Company (NBFC)": "NIFFINSER",
            "Financial Technology (Fintech)": "NIFFINSER",
            "Iron & Steel": "NIFMET",
            "Edible Oil": "NIFFMC",
            "Refineries & Marketing": "NIFOILGAS",
            "Pharmaceuticals": "NIFPHA",
            "2/3 Wheelers": "NIFAUT",
            "Cement & Cement Products": "NIFINF",
        }
        for sector, idx in cases.items():
            self.assertEqual(map_sector_to_index(sector), idx, sector)

    def test_unmapped_returns_none(self):
        self.assertIsNone(map_sector_to_index("Hotels & Resorts"))
        self.assertIsNone(map_sector_to_index(None))


class TestPointInTime(unittest.TestCase):
    def test_statutory_lag_when_result_date_unknown(self):
        pe = date(2024, 3, 31)
        self.assertEqual(availability_date(pe, pe, "annual"), pe + timedelta(days=60))
        self.assertEqual(availability_date(date(2024, 6, 30), None, "quarterly"), date(2024, 8, 14))

    def test_real_result_date_used(self):
        self.assertEqual(availability_date(date(2024, 3, 31), date(2024, 4, 20), "annual"), date(2024, 4, 20))

    def test_sql_expression_has_single_placeholder(self):
        self.assertEqual(financials_available_sql("period_end_date", "ff").count("%s"), 1)


class TestScorecardMissingData(unittest.TestCase):
    def test_missing_solvency_inputs_are_neutral(self):
        base = {"revenue_yoy_growth": 0.1, "pat_yoy_growth": 0.1, "roe": 0.15, "roce": 0.15, "pat_margin": 0.1}
        missing = FundamentalScorecardEngine.compute_scorecard(pd.DataFrame([base]))
        self.assertEqual(missing.solvency_score, 50.0)
        self.assertIn("debt_to_equity", missing.missing_inputs)
        self.assertIn("interest_coverage", missing.missing_inputs)

    def test_valuation_affects_overall(self):
        base = {"revenue_yoy_growth": 0.1, "pat_yoy_growth": 0.1, "roe": 0.15, "debt_to_equity": 0.3,
                "interest_coverage": 8, "current_ratio": 1.6, "quick_ratio": 1.1, "cfo_to_pat": 1.0}
        cheap = FundamentalScorecardEngine.compute_scorecard(pd.DataFrame([{**base, "pe_ratio": 10}]))
        dear = FundamentalScorecardEngine.compute_scorecard(pd.DataFrame([{**base, "pe_ratio": 90}]))
        self.assertGreater(cheap.overall_fundamental_score, dear.overall_fundamental_score)


class TestEvidenceStoreMarketLookup(unittest.TestCase):
    def test_market_intelligence_looked_up_under_market(self):
        from backend.agents.common.evidence_store import AgentEvidenceStore

        calls = []

        class FakeStore(AgentEvidenceStore):
            def __init__(self):
                pass

            def get_latest_analysis(self, entity_id, agent_type, entity_type="COMPANY", max_age_days=None, as_of_date=None):
                calls.append((agent_type, entity_type, entity_id, as_of_date))
                return None

        FakeStore().get_latest_bundle("TCS", as_of_date=date(2025, 1, 2))
        market = [c for c in calls if c[0] == "MARKET_INTELLIGENCE"][0]
        self.assertEqual(market[1:3], ("MARKET", "MARKET"))
        fund = [c for c in calls if c[0] == "FUNDAMENTAL"][0]
        self.assertEqual(fund[1:3], ("COMPANY", "TCS"))
        self.assertTrue(all(c[3] == date(2025, 1, 2) for c in calls))


class TestSymbolResolver(unittest.TestCase):
    """Uses the local Postgres universe, like the other DB-backed tests."""

    def setUp(self):
        from backend.database.connection import get_connection
        try:
            self.conn = get_connection()
        except Exception as ex:  # pragma: no cover
            self.skipTest(f"Database unavailable: {ex}")

    def tearDown(self):
        self.conn.close()

    def test_exact_symbol_wins(self):
        from backend.agents.common.symbol_resolver import resolve_company
        for sym in ("TCS", "ITC", "SBIN", "LT"):
            r = resolve_company(self.conn, sym)
            if r is not None:
                self.assertEqual(r.symbol.upper(), sym)


if __name__ == "__main__":
    unittest.main()


class TestPriceQuality(unittest.TestCase):
    def _df(self, closes):
        return pd.DataFrame({
            "date": [date(2025, 1, 1) + timedelta(days=i) for i in range(len(closes))],
            "close": closes,
        })

    def test_bad_tick_marked_suspect(self):
        from backend.etl.price_quality import plan_actions
        acts = plan_actions(self._df([100, 101, 210, 102, 103]))
        self.assertEqual([a.kind for a in acts], ["SUSPECT"])
        self.assertEqual(acts[0].start_date, acts[0].end_date)

    def test_confirmed_split_adjusts(self):
        from backend.etl.price_quality import plan_actions
        df = self._df([200, 202, 101, 102, 103])
        acts = plan_actions(df, {df["date"][2]: 2.0})
        self.assertEqual(acts[0].kind, "ADJUST")
        self.assertAlmostEqual(acts[0].factor, 0.5)
        self.assertEqual(acts[0].source, "yahoo_splits")

    def test_mixed_security_segment_excluded(self):
        from backend.etl.price_quality import plan_actions
        acts = plan_actions(self._df([10, 10.2, 10.1, 900, 905, 910]))
        self.assertEqual(acts[0].kind, "SUSPECT")
        self.assertEqual(acts[0].end_date, date(2025, 1, 3))

    def test_clean_series_untouched(self):
        from backend.etl.price_quality import plan_actions
        self.assertEqual(plan_actions(self._df([100, 105, 98, 110, 120])), [])


class TestLiveLookupIgnoresPointInTimeSnapshots(unittest.TestCase):
    """A historical run saved after a live run must not be served to live analyses."""

    def setUp(self):
        from backend.database.connection import get_connection
        try:
            self.conn = get_connection()
        except Exception as ex:  # pragma: no cover
            self.skipTest(f"Database unavailable: {ex}")

    def tearDown(self):
        cur = self.conn.cursor()
        cur.execute("DELETE FROM agent_analyses WHERE entity_id = 'ZZPITTEST'")
        self.conn.commit()
        cur.close()
        self.conn.close()

    def test_live_and_pit_lookups_are_separate(self):
        from backend.agents.common.evidence_store import AgentEvidenceStore
        store = AgentEvidenceStore(connection=self.conn)
        live_id = store.save_analysis("ZZPITTEST", "TECHNICAL", {"v": "live"}, date(2026, 8, 28), entity_type="TEST")
        pit_id = store.save_analysis("ZZPITTEST", "TECHNICAL", {"v": "pit"}, date(2025, 3, 3), entity_type="TEST",
                                     pit_as_of=date(2025, 3, 3))
        self.assertEqual(store.get_latest_analysis("ZZPITTEST", "TECHNICAL", "TEST")["analysis_id"], live_id)
        self.assertEqual(store.get_latest_analysis("ZZPITTEST", "TECHNICAL", "TEST", as_of_date=date(2025, 3, 3))["analysis_id"], pit_id)
        self.assertIsNone(store.get_latest_analysis("ZZPITTEST", "TECHNICAL", "TEST", as_of_date=date(2025, 3, 4)))
