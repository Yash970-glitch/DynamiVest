"""Tests for the walk-forward technical forecaster (synthetic data, no database)."""

import unittest
from datetime import date

import numpy as np
import pandas as pd

from backend.agents.technical.ml.dataset import FEATURES, HORIZON, build_panel
from backend.agents.technical.ml.model import CrossSectionalDriftModel, GBMBaseline
from backend.agents.technical.ml.walkforward import WalkForward, score
from backend.agents.technical.ml import forecaster as fc_mod


def _synthetic(n_stocks=60, n_days=900, seed=1):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2021-01-01", periods=n_days).date
    rows = []
    for cid in range(n_stocks):
        mu = rng.normal(0.0003, 0.0004)
        lr = rng.normal(mu, 0.018, n_days)
        close = 100 * np.exp(np.cumsum(lr))
        vol = rng.integers(1e5, 1e6, n_days)
        rows.append(pd.DataFrame({"company_id": cid, "symbol": f"S{cid}", "date": dates, "close": close, "volume": vol}))
    prices = pd.concat(rows, ignore_index=True)
    mkt = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, n_days))), index=pd.to_datetime(dates))
    vix = pd.Series(15.0, index=pd.to_datetime(dates))
    return prices, mkt, vix


class TestDatasetPointInTime(unittest.TestCase):
    def test_features_do_not_depend_on_future_prices(self):
        prices, mkt, vix = _synthetic(n_stocks=12, n_days=400)
        full = build_panel(prices, mkt, vix)
        cutoff = sorted(prices["date"].unique())[300]
        trunc = build_panel(prices[prices["date"] <= cutoff], mkt[mkt.index <= pd.Timestamp(cutoff)], vix)
        a = full[full["date"] == pd.Timestamp(cutoff)].set_index("company_id")[FEATURES]
        b = trunc[trunc["date"] == pd.Timestamp(cutoff)].set_index("company_id")[FEATURES]
        pd.testing.assert_frame_equal(a.sort_index(), b.sort_index(), check_exact=False, rtol=1e-9)

    def test_label_is_forward_return(self):
        prices, mkt, vix = _synthetic(n_stocks=2, n_days=100)
        p = build_panel(prices, mkt, vix)
        s0 = p[p["company_id"] == 0].reset_index(drop=True)
        expected = np.log(s0["close"].iloc[HORIZON] / s0["close"].iloc[0])
        self.assertAlmostEqual(s0["label"].iloc[0], expected, places=10)
        self.assertTrue(s0["label"].iloc[-HORIZON:].isna().all())


class TestWalkForward(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        prices, mkt, vix = _synthetic()
        cls.panel = build_panel(prices, mkt, vix)
        cls.wf = WalkForward(cls.panel, min_train_dates=300)

    def test_training_labels_realised_before_test_date(self):
        for t in self.wf.test_dates[:5]:
            train = self.wf.train_set(t)
            self.assertTrue((pd.to_datetime(train["label_end_date"]) < t).all())

    def test_test_dates_do_not_overlap(self):
        gaps = np.diff([t.value for t in self.wf.test_dates])
        self.assertTrue(len(gaps) > 0)
        idx = {d: i for i, d in enumerate(sorted(self.wf.labelled["date"].unique()))}
        steps = np.diff([idx[np.datetime64(t)] for t in self.wf.test_dates])
        self.assertTrue((steps >= HORIZON).all())

    def test_model_roundtrip(self):
        t = self.wf.test_dates[-1]
        m = CrossSectionalDriftModel(features=["z_gbm_drift", "z_r63"], alpha=100).fit(self.wf.train_set(t))
        m2 = CrossSectionalDriftModel.from_dict(m.to_dict())
        test = self.wf.test_set(t)
        pd.testing.assert_frame_equal(m.predict_quantiles(test), m2.predict_quantiles(test))

    def test_scores_same_rows_for_all_models(self):
        rows = self.wf.test_set(self.wf.test_dates[-1])
        g = GBMBaseline.quantiles(rows)
        sc = score(g, rows["label"], rows["date"])
        self.assertEqual(sc["n_predictions"], len(rows))
        self.assertTrue(0 <= sc["coverage_80"] <= 1)


class TestFoldSelection(unittest.TestCase):
    def test_historical_as_of_uses_fold_trained_before_it(self):
        fake = {
            "latest": {"cutoff": "2026-08-01", "model": {"features": ["z_r21"], "alpha": 1, "coef": [0.0],
                                                         "drift": 0.0, "market_sd": 0.05, "resid_sd": 1.0}},
            "folds": [
                {"cutoff": "2024-01-10", "model": {"features": ["z_r21"], "alpha": 1, "coef": [0.1],
                                                   "drift": 0.01, "market_sd": 0.05, "resid_sd": 1.0}},
                {"cutoff": "2024-02-09", "model": {"features": ["z_r21"], "alpha": 1, "coef": [0.2],
                                                   "drift": 0.01, "market_sd": 0.05, "resid_sd": 1.0}},
            ],
        }
        m, cutoff = fc_mod._pick_model(fake, date(2024, 2, 1))
        self.assertEqual(cutoff, "2024-01-10")
        m, cutoff = fc_mod._pick_model(fake, date(2023, 12, 1))
        self.assertIsNone(m)


if __name__ == "__main__":
    unittest.main()
