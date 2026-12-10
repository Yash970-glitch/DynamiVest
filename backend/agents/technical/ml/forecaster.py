"""
Trained technical forecaster used by the Technical Analysis Agent.

Loads the walk-forward artefacts written by scripts/train_technical_model.py
from models/technical/. For a historical as_of date it uses the fold model
whose training labels had all realised before that date, so a backtest never
sees a model trained on its own future.

If no artefacts exist, or as_of predates the first fold, it returns None and
the agent falls back to the labelled GBM baseline.
"""

import json
import logging
import pickle
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from backend.agents.technical.ml.dataset import HORIZON, build_universe_panel
from backend.agents.technical.ml.model import Z90, CrossSectionalDriftModel, CrossSectionalEnsembleModel, GBMBaseline
from backend.agents.technical.schema import ForecastPathPoint, PriceForecast

logger = logging.getLogger(__name__)

MODEL_DIR = Path(__file__).resolve().parents[4] / "models" / "technical"
MODEL_VERSION = "xs-drift-v2"


@lru_cache(maxsize=1)
def _load_artifacts(model_dir: str = str(MODEL_DIR)) -> Optional[Dict]:
    d = Path(model_dir)
    if not (d / "report.json").exists() or not (d / "models.pkl").exists():
        return None
    report = json.loads((d / "report.json").read_text())
    with open(d / "models.pkl", "rb") as fh:  # written locally by scripts/train_technical_model.py
        models = pickle.load(fh)
    return {"report": report, "folds": models["folds"], "latest": models.get("latest")}


@lru_cache(maxsize=4)
def _panel_for(as_of: Optional[date]) -> pd.DataFrame:
    from backend.database.connection import get_connection

    conn = get_connection()
    try:
        return build_universe_panel(conn, as_of=as_of)
    finally:
        conn.close()


def _as_model(m):
    return CrossSectionalDriftModel.from_dict(m) if isinstance(m, dict) else m


def _pick_model(art: Dict, as_of: Optional[date]):
    if as_of is None or as_of >= date.today():
        if art.get("latest"):
            return _as_model(art["latest"]["model"]), art["latest"]["cutoff"]
    eligible = [f for f in art["folds"] if date.fromisoformat(f["cutoff"]) <= (as_of or date.today())]
    if not eligible:
        return None, ""
    f = eligible[-1]
    return _as_model(f["model"]), f["cutoff"]


def _skill_text(holdout: Dict) -> str:
    m, b = holdout.get("model", {}), holdout.get("gbm_baseline", {})
    ic, ic_t = m.get("ic_mean"), m.get("ic_t")
    sig = ic is not None and ic_t is not None and ic > 0 and ic_t >= 2.0
    direction = "shows" if sig else "does not show"
    return (
        f"Out-of-sample (holdout {holdout.get('period', '')}): the model {direction} statistically significant "
        f"ranking skill (IC {ic:+.3f}, t {ic_t:.2f}); 21-day direction hit rate {m.get('hit_rate', 0):.1%} "
        f"vs {b.get('hit_rate', 0):.1%} for the GBM baseline. Its 10th-90th band covered "
        f"{m.get('coverage_80', 0):.1%} of outcomes (target 80%; baseline {b.get('coverage_80', 0):.1%}). "
        + ("Use the median as a weak tilt and the band as the main output." if not sig else
           "Treat the median as a modest, validated tilt.")
    )


def _business_days(start: date, n: int) -> List[str]:
    out, d = [], start
    while len(out) < n:
        d += timedelta(days=1)
        if d.weekday() < 5:
            out.append(d.isoformat())
    return out


def trained_forecast(company_id: int, as_of: Optional[date], horizon_days: int = HORIZON) -> Optional[PriceForecast]:
    art = _load_artifacts()
    if art is None:
        return None
    model, cutoff = _pick_model(art, as_of)
    if model is None:
        return None
    panel = _panel_for(as_of)
    rows = panel[panel["company_id"] == company_id]
    if rows.empty:
        return None
    row = rows.iloc[[-1]]
    if pd.isna(row["vol21"].iloc[0]) or row["n_obs"].iloc[0] < 63:
        return None

    q = model.predict_quantiles(row).iloc[0]
    g = GBMBaseline.quantiles(row).iloc[0]
    last_close = float(row["close"].iloc[0])
    last_date = pd.Timestamp(row["date"].iloc[0]).date()
    med_lr, lo_lr, hi_lr = float(q["q50"]), float(q["q10"]), float(q["q90"])
    sd = (hi_lr - med_lr) / Z90

    dates = _business_days(last_date, horizon_days)
    path = []
    for h in range(1, horizon_days + 1):
        frac = h / HORIZON
        m_h = med_lr * frac
        s_h = sd * np.sqrt(frac)
        path.append(ForecastPathPoint(
            step=h,
            forecast_date=dates[h - 1],
            predicted_close=round(last_close * float(np.exp(m_h + 0.5 * s_h ** 2)), 2),
            lower_bound_10th=round(last_close * float(np.exp(m_h - Z90 * s_h)), 2),
            median_bound_50th=round(last_close * float(np.exp(m_h)), 2),
            upper_bound_90th=round(last_close * float(np.exp(m_h + Z90 * s_h)), 2),
        ))
    term = path[-1]
    band_pct = (term.upper_bound_90th - term.lower_bound_10th) / last_close

    report = art["report"]
    holdout = dict(report.get("holdout", {}))
    holdout["period"] = f"{report['holdout_period']['first']} to {report['holdout_period']['last']}"
    return PriceForecast(
        model_version=f"{MODEL_VERSION} (fold cutoff {cutoff})",
        forecast_horizon_days=horizon_days,
        current_price=round(last_close, 2),
        projected_price_terminal=term.median_bound_50th,
        expected_forward_return_pct=round((np.exp(med_lr) - 1) * 100, 2),
        lower_bound_terminal_10th=term.lower_bound_10th,
        upper_bound_terminal_90th=term.upper_bound_90th,
        uncertainty_score=round(float(np.clip(band_pct / 0.40, 0.10, 1.0)), 2),
        forecast_path=path,
        sample_paths_count=0,
        methodology=(
            f"Median = universe 21-day drift ({model.drift_ * 100:+.2f}%) + "
            f"{'ridge+boosted ensemble' if isinstance(model, CrossSectionalEnsembleModel) else 'gradient-boosted' if 'Boosted' in type(model).__name__ else 'ridge'}-predicted relative return "
            f"from per-date z-scored features {', '.join(f.replace('z_', '') for f in model.features)}; "
            f"band = stock residual spread x own volatility combined with market dispersion, scaled to 80% "
            f"coverage on validation data. Trained on labels realised before {cutoff}; "
            f"selected by walk-forward ({report['selected']['selection_rule']})."
        ),
        is_heuristic=False,
        skill_assessment=_skill_text(holdout),
        validation={"holdout": holdout, "selected": report["selected"]},
        baseline_comparison={
            "model": "gbm-baseline (analytic)",
            "expected_forward_return_pct": float(round((np.exp(float(g["q50"])) - 1) * 100, 2)),
            "lower_bound_terminal_10th": float(round(last_close * float(np.exp(g["q10"])), 2)),
            "upper_bound_terminal_90th": float(round(last_close * float(np.exp(g["q90"])), 2)),
        },
        feature_contributions=model.contributions(row.iloc[0]),
    )
