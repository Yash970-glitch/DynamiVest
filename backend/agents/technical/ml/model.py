"""
Forecasting models for the 21-day forward log return.

CrossSectionalDriftModel
    median = universe drift + stock-specific relative return
    - universe drift: either expanding mean or recency-weighted EWMA of realized
      cross-sectional 21-day log returns prior to cutoff;
    - relative return: ridge regression of the cross-sectionally demeaned,
      volatility-normalised label on per-date z-scored technical features;
    - band: stock residual spread (scaled by the stock's own volatility)
      combined with the dispersion of the market's 21-day return, then widened
      or narrowed by a coverage factor fitted so the 10th to 90th band holds
      about 80% of outcomes on validation data.

CrossSectionalBoostedModel
    Gradient-boosted tree ensemble (HistGradientBoostingRegressor) on the
    cross-sectional relative return.

CrossSectionalEnsembleModel
    Blended Ridge + Boosted cross-sectional relative return with recency-weighted
    EWMA market drift, reducing variance and adapting drift to regime changes.

GBMBaseline
    Analytic equivalent of the previous Monte Carlo GBM forecaster (clipped
    trailing drift, clipped volatility, temperature 0.8), scored on the same
    samples so the comparison is like for like.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from backend.agents.technical.ml.dataset import HORIZON

Z90 = 1.2815515655446004


def _vol_scale(df: pd.DataFrame) -> np.ndarray:
    return (df["vol21"].to_numpy(dtype=float) * np.sqrt(HORIZON)).clip(1e-4, None)


def _compute_drift(train: pd.DataFrame, halflife: Optional[float]) -> float:
    if halflife is None or halflife <= 0:
        return float(train["label"].mean())
    daily = train.groupby("date")["label"].mean().sort_index()
    return float(daily.ewm(halflife=halflife).mean().iloc[-1])


def _residual_sd(y_rel: np.ndarray, pred_rel: np.ndarray) -> float:
    resid = y_rel - pred_rel
    q10, q90 = np.quantile(resid, [0.10, 0.90])
    return float((q90 - q10) / (2 * Z90))


@dataclass
class CrossSectionalDriftModel:
    features: List[str]
    alpha: float = 1000.0
    coverage_factor: float = 1.0
    drift_halflife: Optional[float] = None
    coef_: np.ndarray = None
    drift_: float = 0.0
    market_sd_: float = 0.0
    resid_sd_: float = 1.0
    n_train_: int = 0
    train_start_: str = ""
    train_end_: str = ""

    def _prepare_target(self, train: pd.DataFrame) -> np.ndarray:
        date_mean = train.groupby("date")["label"].transform("mean")
        y = np.clip((train["label"] - date_mean).to_numpy() / _vol_scale(train), -6, 6)
        return y - y.mean()

    def _finalize_fit(self, train: pd.DataFrame, y: np.ndarray, pred_tr: np.ndarray) -> None:
        self.resid_sd_ = _residual_sd(y, pred_tr)
        self.drift_ = _compute_drift(train, self.drift_halflife)
        self.market_sd_ = float(train.groupby("date")["label"].mean().std())
        self.n_train_ = int(len(train))
        self.train_start_ = str(pd.Timestamp(train["date"].min()).date())
        self.train_end_ = str(pd.Timestamp(train["label_end_date"].max()).date()) if "label_end_date" in train else ""

    def _quantiles_from_rel(self, df: pd.DataFrame, rel_z: np.ndarray) -> pd.DataFrame:
        scale = _vol_scale(df)
        rel = rel_z * scale
        med = self.drift_ + rel
        sd = np.sqrt((self.resid_sd_ * scale) ** 2 + self.market_sd_ ** 2) * self.coverage_factor
        return pd.DataFrame(
            {"q10": med - Z90 * sd, "q50": med, "q90": med + Z90 * sd, "relative": rel},
            index=df.index,
        )

    def fit(self, train: pd.DataFrame) -> "CrossSectionalDriftModel":
        y = self._prepare_target(train)
        X = train[self.features].to_numpy(dtype=float)
        A = X.T @ X + self.alpha * np.eye(X.shape[1])
        self.coef_ = np.linalg.solve(A, X.T @ y)
        self._finalize_fit(train, y, X @ self.coef_)
        return self

    def predict_quantiles(self, df: pd.DataFrame) -> pd.DataFrame:
        """10th, 50th and 90th percentile of the 21-day log return, per row."""
        rel_z = df[self.features].to_numpy(dtype=float) @ self.coef_
        return self._quantiles_from_rel(df, rel_z)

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
            "drift_halflife": self.drift_halflife,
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
        m = cls(
            features=d["features"],
            alpha=d["alpha"],
            coverage_factor=d.get("coverage_factor", 1.0),
            drift_halflife=d.get("drift_halflife"),
        )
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
    Gradient-boosted tree ensemble (scikit-learn HistGradientBoostingRegressor)
    on cross-sectional relative returns. `alpha` is L2 regularisation.
    """

    max_iter: int = 250
    learning_rate: float = 0.04
    max_depth: int = 4
    min_samples_leaf: int = 250
    estimator_: object = None

    def fit(self, train: pd.DataFrame) -> "CrossSectionalBoostedModel":
        from sklearn.ensemble import HistGradientBoostingRegressor

        y = self._prepare_target(train)
        X = train[self.features].to_numpy(dtype=float)
        self.estimator_ = HistGradientBoostingRegressor(
            max_iter=self.max_iter,
            learning_rate=self.learning_rate,
            max_depth=self.max_depth,
            l2_regularization=self.alpha,
            min_samples_leaf=self.min_samples_leaf,
            random_state=0,
        ).fit(X, y)
        self.coef_ = np.zeros(len(self.features))
        self._finalize_fit(train, y, self.estimator_.predict(X))
        return self

    def predict_quantiles(self, df: pd.DataFrame) -> pd.DataFrame:
        rel_z = self.estimator_.predict(df[self.features].to_numpy(dtype=float))
        return self._quantiles_from_rel(df, rel_z)

    def contributions(self, row: pd.Series) -> Dict[str, float]:
        rel = float(self.predict_quantiles(row.to_frame().T)["relative"].iloc[0])
        return {"boosted_relative_return": float(round(rel * 100, 3))}

    def to_dict(self) -> Dict:
        d = super().to_dict()
        d.update({
            "kind": "cross_sectional_boosted",
            "max_iter": self.max_iter,
            "learning_rate": self.learning_rate,
            "max_depth": self.max_depth,
            "min_samples_leaf": self.min_samples_leaf,
        })
        return d


@dataclass
class CrossSectionalEnsembleModel(CrossSectionalBoostedModel):
    """
    Blends regularized Ridge (`ridge_weight`) and HistGradientBoostingRegressor
    (`1 - ridge_weight`) on cross-sectional relative returns with recency-weighted
    EWMA market drift (`drift_halflife` in trading sessions).
    """

    ridge_alpha: float = 10_000.0
    ridge_weight: float = 0.4
    drift_halflife: Optional[float] = 10.0

    def fit(self, train: pd.DataFrame) -> "CrossSectionalEnsembleModel":
        from sklearn.ensemble import HistGradientBoostingRegressor

        y = self._prepare_target(train)
        X = train[self.features].to_numpy(dtype=float)
        A = X.T @ X + self.ridge_alpha * np.eye(X.shape[1])
        self.coef_ = np.linalg.solve(A, X.T @ y)
        self.estimator_ = HistGradientBoostingRegressor(
            max_iter=self.max_iter,
            learning_rate=self.learning_rate,
            max_depth=self.max_depth,
            l2_regularization=self.alpha,
            min_samples_leaf=self.min_samples_leaf,
            random_state=0,
        ).fit(X, y)
        pred_tr = self.ridge_weight * (X @ self.coef_) + (1.0 - self.ridge_weight) * self.estimator_.predict(X)
        self._finalize_fit(train, y, pred_tr)
        return self

    def predict_quantiles(self, df: pd.DataFrame) -> pd.DataFrame:
        X = df[self.features].to_numpy(dtype=float)
        rel_z = self.ridge_weight * (X @ self.coef_) + (1.0 - self.ridge_weight) * self.estimator_.predict(X)
        return self._quantiles_from_rel(df, rel_z)

    def contributions(self, row: pd.Series) -> Dict[str, float]:
        scale = float(row["vol21"]) * np.sqrt(HORIZON)
        out = {
            f.replace("z_", ""): float(round(self.ridge_weight * float(row[f]) * float(c) * scale * 100, 3))
            for f, c in zip(self.features, self.coef_)
        }
        rel = float(self.predict_quantiles(row.to_frame().T)["relative"].iloc[0])
        out["boosted_residual"] = float(round(rel * 100 - sum(out.values()), 3))
        return out

    def to_dict(self) -> Dict:
        d = super().to_dict()
        d.update({
            "kind": "cross_sectional_ensemble",
            "ridge_alpha": self.ridge_alpha,
            "ridge_weight": self.ridge_weight,
        })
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
