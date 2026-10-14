"""
Forecasting models for the 21-day forward log return.

CrossSectionalDriftModel
    median = universe drift + stock-specific relative return
    - universe drift: average 21-day log return of all stocks over the training
      window (the model does not try to time the market);
    - relative return: ridge regression of the cross-sectionally demeaned,
      volatility-normalised label on per-date z-scored technical features;
    - band: stock residual spread (scaled by the stock's own volatility)
      combined with the dispersion of the market's 21-day return, then widened
      or narrowed by a coverage factor fitted so the 10th to 90th band holds
      about 80% of outcomes on validation data.

GBMBaseline
    Analytic equivalent of the previous Monte Carlo GBM forecaster (clipped
    trailing drift, clipped volatility, temperature 0.8), scored on the same
    samples so the comparison is like for like.
"""

from dataclasses import dataclass, field
from typing import Dict, List

import numpy as np
import pandas as pd

from backend.agents.technical.ml.dataset import HORIZON

Z90 = 1.2815515655446004


def _vol_scale(df: pd.DataFrame) -> np.ndarray:
    return (df["vol21"].to_numpy(dtype=float) * np.sqrt(HORIZON)).clip(1e-4, None)


@dataclass
class CrossSectionalDriftModel:
    features: List[str]
    alpha: float = 1000.0
    coverage_factor: float = 1.0
    coef_: np.ndarray = None
    drift_: float = 0.0
    market_sd_: float = 0.0
    resid_sd_: float = 1.0
    n_train_: int = 0
    train_start_: str = ""
    train_end_: str = ""

    def fit(self, train: pd.DataFrame) -> "CrossSectionalDriftModel":
        date_mean = train.groupby("date")["label"].transform("mean")
        y = np.clip((train["label"] - date_mean).to_numpy() / _vol_scale(train), -6, 6)
        y = y - y.mean()
        X = train[self.features].to_numpy(dtype=float)
        A = X.T @ X + self.alpha * np.eye(X.shape[1])
        self.coef_ = np.linalg.solve(A, X.T @ y)
        resid = y - X @ self.coef_
        q10, q90 = np.quantile(resid, [0.10, 0.90])
        self.resid_sd_ = float((q90 - q10) / (2 * Z90))
        self.drift_ = float(train["label"].mean())
        self.market_sd_ = float(train.groupby("date")["label"].mean().std())
        self.n_train_ = int(len(train))
        self.train_start_ = str(pd.Timestamp(train["date"].min()).date())
        self.train_end_ = str(pd.Timestamp(train["label_end_date"].max()).date()) if "label_end_date" in train else ""
        return self

    def predict_quantiles(self, df: pd.DataFrame) -> pd.DataFrame:
        """10th, 50th and 90th percentile of the 21-day log return, per row."""
        scale = _vol_scale(df)
        rel = (df[self.features].to_numpy(dtype=float) @ self.coef_) * scale
        med = self.drift_ + rel
        sd = np.sqrt((self.resid_sd_ * scale) ** 2 + self.market_sd_ ** 2) * self.coverage_factor
        return pd.DataFrame(
            {"q10": med - Z90 * sd, "q50": med, "q90": med + Z90 * sd, "relative": rel},
            index=df.index,
        )

    def contributions(self, row: pd.Series) -> Dict[str, float]:
        """Per-feature contribution to the relative return, in percent log return."""
        scale = float(row["vol21"]) * np.sqrt(HORIZON)
        return {
            f.replace("z_", ""): float(round(float(row[f]) * float(c) * scale * 100, 3))
            for f, c in zip(self.features, self.coef_)
        }

    def to_dict(self) -> Dict:
        return {
            "kind": "cross_sectional_drift",
            "features": self.features,
            "alpha": self.alpha,
            "coverage_factor": self.coverage_factor,
            "coef": [float(c) for c in self.coef_],
            "drift": self.drift_,
            "market_sd": self.market_sd_,
            "resid_sd": self.resid_sd_,
            "n_train": self.n_train_,
            "train_start": self.train_start_,
            "train_end": self.train_end_,
        }

    @classmethod
    def from_dict(cls, d: Dict) -> "CrossSectionalDriftModel":
        m = cls(features=d["features"], alpha=d["alpha"], coverage_factor=d.get("coverage_factor", 1.0))
        m.coef_ = np.array(d["coef"], dtype=float)
        m.drift_ = d["drift"]
        m.market_sd_ = d["market_sd"]
        m.resid_sd_ = d["resid_sd"]
        m.n_train_ = d.get("n_train", 0)
        m.train_start_ = d.get("train_start", "")
        m.train_end_ = d.get("train_end", "")
        return m


@dataclass
class CrossSectionalBoostedModel(CrossSectionalDriftModel):
    """
    Same target, drift and band construction as the ridge model, with the
    relative return from a shallow gradient-boosted tree ensemble
    (scikit-learn HistGradientBoostingRegressor). `alpha` is used as the
    L2 regularisation of the leaves.
    """

    max_iter: int = 200
    learning_rate: float = 0.05
    max_depth: int = 3
    estimator_: object = None

    def fit(self, train: pd.DataFrame) -> "CrossSectionalBoostedModel":
        from sklearn.ensemble import HistGradientBoostingRegressor

        date_mean = train.groupby("date")["label"].transform("mean")
        y = np.clip((train["label"] - date_mean).to_numpy() / _vol_scale(train), -6, 6)
        y = y - y.mean()
        X = train[self.features].to_numpy(dtype=float)
        self.estimator_ = HistGradientBoostingRegressor(
            max_iter=self.max_iter, learning_rate=self.learning_rate, max_depth=self.max_depth,
            l2_regularization=self.alpha, min_samples_leaf=200, random_state=0,
        ).fit(X, y)
        resid = y - self.estimator_.predict(X)
        q10, q90 = np.quantile(resid, [0.10, 0.90])
        self.resid_sd_ = float((q90 - q10) / (2 * Z90))
        self.coef_ = np.zeros(len(self.features))
        self.drift_ = float(train["label"].mean())
        self.market_sd_ = float(train.groupby("date")["label"].mean().std())
        self.n_train_ = int(len(train))
        self.train_start_ = str(pd.Timestamp(train["date"].min()).date())
        self.train_end_ = str(pd.Timestamp(train["label_end_date"].max()).date()) if "label_end_date" in train else ""
        return self

    def predict_quantiles(self, df: pd.DataFrame) -> pd.DataFrame:
        scale = _vol_scale(df)
        rel = self.estimator_.predict(df[self.features].to_numpy(dtype=float)) * scale
        med = self.drift_ + rel
        sd = np.sqrt((self.resid_sd_ * scale) ** 2 + self.market_sd_ ** 2) * self.coverage_factor
        return pd.DataFrame(
            {"q10": med - Z90 * sd, "q50": med, "q90": med + Z90 * sd, "relative": rel},
            index=df.index,
        )

    def contributions(self, row: pd.Series) -> Dict[str, float]:
        # Trees have no additive coefficients; report the total relative tilt only.
        rel = float(self.predict_quantiles(row.to_frame().T)["relative"].iloc[0])
        return {"boosted_relative_return": float(round(rel * 100, 3))}

    def to_dict(self) -> Dict:
        d = super().to_dict()
        d.update({"kind": "cross_sectional_boosted", "max_iter": self.max_iter,
                  "learning_rate": self.learning_rate, "max_depth": self.max_depth})
        return d


class GBMBaseline:
    """Analytic version of the previous Monte Carlo GBM baseline."""

    TEMPERATURE = 0.8

    @classmethod
    def quantiles(cls, df: pd.DataFrame) -> pd.DataFrame:
        drift = df["gbm_drift"].to_numpy(dtype=float)
        vol = df["gbm_vol"].to_numpy(dtype=float)
        sd = vol * cls.TEMPERATURE * np.sqrt(HORIZON)
        med = drift * HORIZON
        return pd.DataFrame({"q10": med - Z90 * sd, "q50": med, "q90": med + Z90 * sd}, index=df.index)
