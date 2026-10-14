#!/usr/bin/env python3
"""
Detect split/bonus breaks, bad ticks and mixed-security segments in daily
prices and record corrections for the price_history_clean view.

Usage: .venv/bin/python scripts/run_price_quality.py [SYMBOL ...] [--no-yahoo]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.database.connection import get_connection
from backend.etl.price_quality import run_price_quality
from backend.features.technical.engine import TechnicalFeatureEngine
from backend.features.technical.feature_loader import TechnicalFeatureLoader


def recompute_technical_features(conn, symbols):
    """Rebuild technical features from the clean price view for corrected symbols."""
    loader = TechnicalFeatureLoader(conn)
    for sym in symbols:
        company_id = loader.get_company_id(sym)
        cur = conn.cursor()
        cur.execute("DELETE FROM technical_features WHERE company_id = %s AND timeframe = '1d'", (company_id,))
        cur.close()
        df_price = loader.fetch_price_history(company_id=company_id, timeframe="1d")
        if len(df_price) >= 30:
            feats = TechnicalFeatureEngine.compute_features(df_price, calculation_version="v1")
            loader.save_features(company_id=company_id, features_df=feats, timeframe="1d")
        conn.commit()
        print(f"Recomputed technical features for {sym} ({len(df_price)} clean candles)")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    use_yahoo = "--no-yahoo" not in sys.argv
    conn = get_connection()
    try:
        report = run_price_quality(conn, symbols=args or None, use_yahoo=use_yahoo)
        recompute_technical_features(conn, sorted({r["symbol"] for r in report}))
    finally:
        conn.close()
    for r in report:
        print(f"{r['symbol']:<12} {r['kind']:<8} {r.get('effective_date') or (str(r.get('start_date')) + '..' + str(r.get('end_date')))}  {r['reason']}")
    print(f"{len(report)} corrections recorded.")


if __name__ == "__main__":
    main()
