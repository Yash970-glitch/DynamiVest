"""
Walk-forward validation and model selection for the technical forecaster.

Protocol
- Test dates are every 21st trading day, so test labels never overlap.
- At each test date t a model is trained only on samples whose label had fully
  realised before t (label_end_date < t), a purge of one horizon.
- Training rows are thinned to every 5th trading day to limit near-duplicates.
- Test dates are split in time: the first half (validation) picks the model
  family, feature set, penalty, drift halflife and band width; the second half
  (holdout) is scored once with that choice. Holdout numbers are the honest
  out-of-sample result.
- The GBM baseline and a zero-return forecast are scored on the exact same rows.
"""

from dataclasses import dataclass, field
from itertools import product
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from backend.agents.technical.ml.dataset import FEATURE_SETS, HORIZON, usable_rows
from backend.agents.technical.ml.model import (
    Z90, CrossSectionalBoostedModel, CrossSectionalDriftModel, CrossSectionalEnsembleModel, GBMBaseline,
)

ALPHAS = (10.0, 1_000.0, 100_000.0)
BOOSTED_L2 = (10.0, 20.0)


def _has_sklearn() -> bool:
    try:
        import sklearn  # noqa: F401
        return True
    except ImportError:
        return False


def make_model(kind: str, features: List[str], alpha: float, coverage: float = 1.0,
               drift_halflife: Optional[float] = None):
    if kind == "ensemble":
        return CrossSectionalEnsembleModel(
            features=features, alpha=alpha, coverage_factor=coverage,
            drift_halflife=drift_halflife if drift_halflife is not None else 10.0,
        )
    if kind == "boosted":
        return CrossSectionalBoostedModel(
            features=features, alpha=alpha, coverage_factor=coverage, drift_halflife=drift_halflife,
        )
    return CrossSectionalDriftModel(
        features=features, alpha=alpha, coverage_factor=coverage, drift_halflife=drift_halflife,
    )


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 10 or np.std(a) == 0 or np.std(b) == 0:
        return np.nan
    return float(np.corrcoef(pd.Series(a).rank(), pd.Series(b).rank())[0, 1])


def score(preds: pd.DataFrame, y: pd.Series, dates: pd.Series) -> Dict[str, float]:
    yv = y.to_numpy(dtype=float)
    med = preds["q50"].to_numpy(dtype=float)
    q = {c: preds[c].to_numpy(dtype=float) for c in ("q10", "q50", "q90")}
    pin = np.mean([
        np.mean(np.maximum(lvl * (yv - q[c]), (lvl - 1) * (yv - q[c])))
        for lvl, c in ((0.1, "q10"), (0.5, "q50"), (0.9, "q90"))
    ])
    out = {
        "n_predictions": int(len(yv)),
        "hit_rate": float(np.mean(np.sign(med) == np.sign(yv))),
        "mae_pct": float(np.mean(np.abs(med - yv)) * 100),
        "coverage_80": float(np.mean((yv >= q["q10"]) & (yv <= q["q90"]))),
        "pinball": float(pin * 100),
    }
    ics, spreads = [], []
    frame = pd.DataFrame({"d": dates.to_numpy(), "p": med, "y": yv})
    for _, g in frame.groupby("d"):
        ic = _spearman(g["p"].to_numpy(), g["y"].to_numpy())
        if not np.isnan(ic):
            ics.append(ic)
        if len(g) >= 50 and g["p"].nunique() > 10:
            lo, hi = g["p"].quantile([0.1, 0.9])
            spreads.append(g.loc[g["p"] >= hi, "y"].mean() - g.loc[g["p"] <= lo, "y"].mean())
    ics_a = np.array(ics)
    out["ic_mean"] = float(ics_a.mean()) if len(ics_a) else None
    out["ic_t"] = float(ics_a.mean() / (ics_a.std(ddof=1) / np.sqrt(len(ics_a)))) if len(ics_a) > 2 else None
    out["top_minus_bottom_pct"] = float(np.mean(spreads) * 100) if spreads else None
    out["n_test_dates"] = int(frame["d"].nunique())
    return out


@dataclass
class WalkForwardReport:
    selected: Dict = field(default_factory=dict)
    candidates: List[Dict] = field(default_factory=list)
    validation_period: Dict[str, str] = field(default_factory=dict)
    holdout_period: Dict[str, str] = field(default_factory=dict)
    holdout: Dict[str, Dict] = field(default_factory=dict)
    full_period: Dict[str, Dict] = field(default_factory=dict)
    fold_models: List[Dict] = field(default_factory=list)
    universe_size: int = 0

    def to_dict(self) -> Dict:
        return {k: v for k, v in self.__dict__.items()}


class WalkForward:
    def __init__(self, panel: pd.DataFrame, min_train_dates: int = 250, train_stride: int = 5):
        data = panel[usable_rows(panel)]
        self.labelled = data[data["label"].notna()].copy()
        self.labelled["label_end_ts"] = pd.to_datetime(self.labelled["label_end_date"])
        all_dates = np.array(sorted(data["date"].unique()))
        self.train_dates = set(all_dates[::train_stride])
        label_dates = np.array(sorted(self.labelled["date"].unique()))
        self.test_dates = [pd.Timestamp(t) for t in label_dates[min_train_dates::HORIZON]]
        self._train_cache: Dict[pd.Timestamp, pd.DataFrame] = {}

    def train_set(self, t: pd.Timestamp) -> pd.DataFrame:
        if t not in self._train_cache:
            lab = self.labelled
            self._train_cache[t] = lab[(lab["label_end_ts"] < t) & lab["date"].isin(self.train_dates)]
        return self._train_cache[t]

    def test_set(self, t: pd.Timestamp) -> pd.DataFrame:
        return self.labelled[self.labelled["date"] == t]

    def _eligible_dates(self, dates: List[pd.Timestamp]) -> List[pd.Timestamp]:
        return [t for t in dates if len(self.train_set(t)) >= 5000 and len(self.test_set(t)) >= 50]

    def predict(self, dates: List[pd.Timestamp], features: List[str], alpha: float, coverage: float = 1.0,
                kind: str = "ridge", drift_halflife: Optional[float] = None) -> Tuple[pd.DataFrame, pd.Series, pd.Series, List[Dict]]:
        preds, ys, ds, models = [], [], [], []
        for t in self._eligible_dates(dates):
            train, test = self.train_set(t), self.test_set(t)
            m = make_model(kind, features, alpha, coverage, drift_halflife=drift_halflife).fit(train)
            preds.append(m.predict_quantiles(test))
            ys.append(test["label"])
            ds.append(test["date"])
            models.append({"cutoff": str(t.date()), "model": m})
        return pd.concat(preds), pd.concat(ys), pd.concat(ds), models

    def baselines(self, dates: List[pd.Timestamp]) -> Dict[str, Dict]:
        elig = self._eligible_dates(dates)
        rows = pd.concat([self.test_set(t) for t in elig])
        sd = rows["vol21"].to_numpy() * np.sqrt(HORIZON)
        zero = pd.DataFrame({"q10": -Z90 * sd, "q50": 0.0, "q90": Z90 * sd}, index=rows.index)
        return {
            "gbm_baseline": score(GBMBaseline.quantiles(rows), rows["label"], rows["date"]),
            "zero_return": score(zero, rows["label"], rows["date"]),
        }

    def run(self) -> WalkForwardReport:
        half = len(self.test_dates) // 2
        val_dates, hold_dates = self.test_dates[:half], self.test_dates[half:]
        elig_val = self._eligible_dates(val_dates)
        elig_hold = self._eligible_dates(hold_dates)
        rep = WalkForwardReport(universe_size=int(self.labelled["company_id"].nunique()))
        rep.validation_period = {"first": str(elig_val[0].date()), "last": str(elig_val[-1].date())}
        rep.holdout_period = {"first": str(elig_hold[0].date()), "last": str(elig_hold[-1].date())}

        grid = [("ridge", name, feats, alpha, None) for (name, feats), alpha in product(FEATURE_SETS.items(), ALPHAS)]
        if _has_sklearn():
            for fname in ("all_technical", "rich_technical", "tech_and_fundamental"):
                for l2 in BOOSTED_L2:
                    grid.append(("boosted", fname, FEATURE_SETS[fname], l2, 10.0))
            for fname in ("rich_technical", "tech_and_fundamental"):
                for l2 in BOOSTED_L2:
                    for hl in (10.0, 15.0):
                        grid.append(("ensemble", fname, FEATURE_SETS[fname], l2, hl))

        best = None
        for kind, name, feats, alpha, hl in grid:
            p, y, d, _ = self.predict(elig_val, feats, alpha, kind=kind, drift_halflife=hl)
            sc = score(p, y, d)
            rep.candidates.append({"model": kind, "feature_set": name, "alpha": alpha, "drift_halflife": hl, "validation": sc})
            if best is None or sc["pinball"] < best[4]["pinball"]:
                best = (kind, name, alpha, hl, sc, p, y)

        kind, name, alpha, hl, _, p, y = best
        # Band width that holds 80% of validation outcomes
        sd = (p["q90"] - p["q50"]).to_numpy() / Z90
        coverage = float(np.quantile(np.abs(y.to_numpy() - p["q50"].to_numpy()) / (Z90 * sd), 0.80))
        rep.selected = {
            "model": kind, "feature_set": name, "features": FEATURE_SETS[name], "alpha": alpha,
            "drift_halflife": hl,
            "coverage_factor": round(coverage, 4),
            "selection_rule": "lowest validation pinball loss; band scaled to 80% validation coverage",
        }

        p_h, y_h, d_h, models_h = self.predict(elig_hold, FEATURE_SETS[name], alpha, coverage, kind=kind, drift_halflife=hl)
        rep.holdout = {"model": score(p_h, y_h, d_h), **self.baselines(elig_hold)}

        p_v, y_v, d_v, models_v = self.predict(elig_val, FEATURE_SETS[name], alpha, coverage, kind=kind, drift_halflife=hl)
        p_all, y_all, d_all = pd.concat([p_v, p_h]), pd.concat([y_v, y_h]), pd.concat([d_v, d_h])
        rep.full_period = {"model": score(p_all, y_all, d_all), **self.baselines(elig_val + elig_hold)}
        rep.fold_models = models_v + models_h
        return rep

    def fit_latest(self, selected: Dict, cutoff: Optional[pd.Timestamp] = None):
        """Model on every realised label before `cutoff` (default: after the last label)."""
        cutoff = cutoff or (self.labelled["label_end_ts"].max() + pd.Timedelta(days=1))
        return make_model(
            selected.get("model", "ridge"), selected["features"], selected["alpha"],
            selected["coverage_factor"], drift_halflife=selected.get("drift_halflife"),
        ).fit(self.train_set(cutoff))
