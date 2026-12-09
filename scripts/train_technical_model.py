#!/usr/bin/env python3
"""
Train and validate the technical forecaster with walk-forward testing.

Writes:
  models/technical/report.json        selection, holdout and full-period metrics
  models/technical/fold_models.json   one model per test date (point-in-time use)
  models/technical/latest_model.json  model trained on every realised label
  reports/technical_walkforward.md    human-readable summary

Usage: .venv/bin/python scripts/train_technical_model.py
"""

import json
import pickle
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.database.connection import get_connection
from backend.agents.technical.ml.dataset import build_universe_panel
from backend.agents.technical.ml.walkforward import WalkForward


def _fmt(v, pct=False, digits=3):
    if v is None:
        return "n/a"
    return f"{v:.1%}" if pct else f"{v:.{digits}f}"


def write_markdown(rep: dict, path: Path):
    lines = [
        "# Technical forecaster: walk-forward validation",
        "",
        f"Generated {date.today()}. Universe: {rep['universe_size']} NSE equity (EQ series) stocks with at least 200 clean daily candles.",
        "Target: 21-trading-day forward log return. Test dates every 21 trading days (no overlapping labels);",
        "each model is trained only on labels that had realised before its test date.",
        "",
        f"Validation (model selection): {rep['validation_period']['first']} to {rep['validation_period']['last']}",
        f"Holdout (reported once): {rep['holdout_period']['first']} to {rep['holdout_period']['last']}",
        "",
        f"Selected: {rep['selected'].get('model', 'ridge')} model, feature set `{rep['selected']['feature_set']}` ({', '.join(rep['selected']['features'])}), "
        f"regularisation {rep['selected']['alpha']:g}, band factor {rep['selected']['coverage_factor']}.",
        "",
    ]
    for title, block in (("Holdout (out-of-sample)", rep["holdout"]), ("Full test period", rep["full_period"])):
        lines += [f"## {title}", "",
                  "| Model | Hit rate | IC mean | IC t | Top-bottom decile (21d) | MAE | 80% band coverage | Pinball |",
                  "|---|---|---|---|---|---|---|---|"]
        for name, m in block.items():
            lines.append(
                f"| {name} | {_fmt(m['hit_rate'], True)} | {_fmt(m['ic_mean'])} | {_fmt(m['ic_t'], digits=2)} | "
                f"{_fmt(m['top_minus_bottom_pct'], digits=2)}{'%' if m['top_minus_bottom_pct'] is not None else ''} | {_fmt(m['mae_pct'], digits=2)}% | "
                f"{_fmt(m['coverage_80'], True)} | {_fmt(m['pinball'])} |"
            )
        lines.append("")
    lines += ["## Validation candidates", "",
              "| Model | Feature set | Alpha / L2 | Pinball | IC mean | Hit rate | Coverage |", "|---|---|---|---|---|---|---|"]
    for c in rep["candidates"]:
        v = c["validation"]
        lines.append(f"| {c.get('model', 'ridge')} | {c['feature_set']} | {c['alpha']:g} | {_fmt(v['pinball'])} | {_fmt(v['ic_mean'])} | "
                     f"{_fmt(v['hit_rate'], True)} | {_fmt(v['coverage_80'], True)} |")
    lines += ["", "Hit rate for `zero_return` is near zero by construction (a zero forecast has no sign).",
              "IC t-statistics below 2 mean ranking skill is not distinguishable from noise."]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")


def main():
    t0 = time.time()
    conn = get_connection()
    try:
        panel = build_universe_panel(conn)
    finally:
        conn.close()
    print(f"Panel: {panel.shape[0]:,} stock-days, built in {time.time() - t0:.1f}s")

    wf = WalkForward(panel)
    rep = wf.run()
    latest = wf.fit_latest(rep.selected)

    out = ROOT / "models" / "technical"
    out.mkdir(parents=True, exist_ok=True)
    d = rep.to_dict()
    folds = d.pop("fold_models")
    with open(out / "models.pkl", "wb") as fh:
        pickle.dump({"folds": folds, "latest": {"cutoff": latest.train_end_, "model": latest}}, fh)
    (out / "report.json").write_text(json.dumps(d, indent=1))
    for stale in ("fold_models.json", "latest_model.json"):
        (out / stale).unlink(missing_ok=True)
    write_markdown(d, ROOT / "reports" / "technical_walkforward.md")

    h = d["holdout"]
    print(f"Selected {d['selected']['feature_set']} alpha={d['selected']['alpha']:g}")
    for name, m in h.items():
        print(f"  holdout {name:<13} hit {m['hit_rate']:.3f}  IC {m['ic_mean'] if m['ic_mean'] is not None else float('nan'):+.3f}"
              f"  coverage {m['coverage_80']:.3f}  pinball {m['pinball']:.3f}")
    print(f"Done in {time.time() - t0:.1f}s. Report: reports/technical_walkforward.md")


if __name__ == "__main__":
    main()
