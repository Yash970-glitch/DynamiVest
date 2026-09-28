"""
Display Market Feature Store Output

Demonstrates and prints tabular index-level feature outputs and cross-index breadth
across market indexes directly from the database.
"""

import pandas as pd
from backend.features.market.service import MarketFeatureService


def show_index_outputs():
    service = MarketFeatureService()

    try:
        indexes = [
            "NIF50", "NIFBAN", "NIFIT", "SNSXSENSEX",
            "NIFPHA", "NIF500", "INDVIX", "NIFFMC",
            "NIFENE", "NIFMET", "NIFAUT", "NIFREA"
        ]

        print("=" * 125)
        print("DYNAMIVEST MARKET FEATURE STORE V1 — LIVE INDEX OUTPUT SUMMARY")
        print("=" * 125)

        rows = []
        for sym in indexes:
            df = service.get_index_features(sym, limit=1)
            if not df.empty:
                r = df.iloc[-1]
                dt_str = str(r["feature_datetime"])[:10]

                def fmt_pct(val, plus=True):
                    if val is None or pd.isna(val):
                        return "N/A"
                    return f"{float(val)*100:+.2f}%" if plus else f"{float(val)*100:.2f}%"

                rows.append({
                    "Symbol": sym,
                    "Name": r["index_name"][:18],
                    "Date": dt_str,
                    "1D Ret": fmt_pct(r["market_return_1d"]),
                    "5D Ret": fmt_pct(r["market_return_5d"]),
                    "21D Ret": fmt_pct(r["market_return_21d"]),
                    "63D Ret": fmt_pct(r["market_return_63d"]),
                    "vs EMA20": fmt_pct(r["price_vs_ema20"]),
                    "vs EMA50": fmt_pct(r["price_vs_ema50"]),
                    "vs EMA200": fmt_pct(r["price_vs_ema200"]),
                    "Vol 20D": fmt_pct(r["market_volatility_20d"], False),
                    "ATR %": fmt_pct(r["market_atr_pct"], False),
                    "Drawdown": fmt_pct(r["market_drawdown_252d"], True),
                })

        df_summary = pd.DataFrame(rows)
        print(df_summary.to_string(index=False))

        print("\n" + "=" * 125)
        print("CROSS-INDEX MARKET BREADTH (Recent Active Trading Days)")
        print("=" * 125)

        breadth_df = service.get_market_breadth(limit=15)
        breadth_rows = []
        for _, r in breadth_df.iterrows():
            if r["valid_indexes_count"] >= 5:
                def fmt_b(val):
                    if val is None or pd.isna(val):
                        return "N/A"
                    return f"{float(val)*100:.1f}%"

                breadth_rows.append({
                    "Date": str(r["feature_datetime"])[:10],
                    "Active": f"{r['valid_indexes_count']}/{r['total_indexes_count']}",
                    "% Pos 1D": fmt_b(r["indexes_positive_1d_pct"]),
                    "% Pos 5D": fmt_b(r["indexes_positive_5d_pct"]),
                    "% Pos 21D": fmt_b(r["indexes_positive_21d_pct"]),
                    "% Pos 63D": fmt_b(r["indexes_positive_63d_pct"]),
                    "% Pos 126D": fmt_b(r["indexes_positive_126d_pct"]),
                    "% > EMA50": fmt_b(r["indexes_above_ema50_pct"]),
                    "% > EMA200": fmt_b(r["indexes_above_ema200_pct"]),
                })

        print(pd.DataFrame(breadth_rows).tail(10).to_string(index=False))
        print("=" * 125)

    finally:
        service.close()


if __name__ == "__main__":
    show_index_outputs()
