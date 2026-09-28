"""
Batch Calculation Script for Market Feature Store V1

Computes all 14 index-level features across all 17 market indexes and
derives the cross-index market breadth features across all trading days.
Persists records to market_index_features and market_breadth_features.
"""

import sys
import time
import pandas as pd
from backend.database.connection import get_connection
from backend.features.market.engine import MarketFeatureEngine
from backend.features.market.feature_loader import MarketFeatureLoader


def compute_all_market_features(timeframe: str = "1d", mode: str = "upsert") -> None:
    """Run end-to-end Market Feature Store precomputations."""
    start_time = time.time()
    conn = get_connection()
    loader = MarketFeatureLoader(conn)

    print("=" * 75)
    print("DynamiVest - Market Feature Store V1 Batch Engine")
    print("=" * 75)
    print(f"Timeframe          : {timeframe}")
    print(f"Insertion Mode     : {mode}")
    print("Feature Scope      : 14 Index-Level Features + 7 Cross-Index Breadth Features")
    print("-" * 75)

    try:
        df_indexes = loader.fetch_market_indexes()
        if df_indexes.empty:
            print("❌ No market indexes found in database.")
            return

        total_indexes = len(df_indexes)
        print(f"Found {total_indexes} registered market indexes in database.\n")

        all_computed_dfs = []
        total_index_feature_rows = 0
        processed_indexes = 0
        skipped_indexes = 0

        # ----------------------------------------------------
        # 1. Compute Index-Level Features (14 Features)
        # ----------------------------------------------------
        print("--- Step 1: Computing Index-Level Market Features ---")
        for _, row in df_indexes.iterrows():
            idx_id = int(row["index_id"])
            symbol = row["index_symbol"]
            name = row["index_name"]

            df_prices = loader.fetch_index_price_history(idx_id, timeframe=timeframe)
            if df_prices.empty:
                print(f"⚠️  [{idx_id:>2}] {symbol:<15} ({name:<30}): No price history, skipped.")
                skipped_indexes += 1
                continue

            df_feats = MarketFeatureEngine.compute_index_features(
                df_index_prices=df_prices,
                index_id=idx_id,
                timeframe=timeframe,
                calculation_version="v1"
            )

            if df_feats.empty:
                skipped_indexes += 1
                continue

            saved_cnt = loader.save_index_features(
                index_id=idx_id,
                features_df=df_feats,
                timeframe=timeframe,
                mode=mode
            )

            total_index_feature_rows += saved_cnt
            processed_indexes += 1
            all_computed_dfs.append(df_feats)

            d_min = str(df_feats["feature_datetime"].min())[:10]
            d_max = str(df_feats["feature_datetime"].max())[:10]
            print(f"✓ [{idx_id:>2}] {symbol:<15} ({name:<30}): {saved_cnt:>5} rows ({d_min} to {d_max})")

        # ----------------------------------------------------
        # 2. Compute Cross-Index Market Breadth Features (7 Features)
        # ----------------------------------------------------
        print("\n--- Step 2: Computing Cross-Index Market Breadth Features ---")
        if all_computed_dfs:
            combined_df = pd.concat(all_computed_dfs, ignore_index=True)
            breadth_df = MarketFeatureEngine.compute_breadth_features(
                df_all_index_features=combined_df,
                df_market_indexes=df_indexes,
                min_valid_indexes=5,
                timeframe=timeframe,
                calculation_version="v1"
            )

            total_breadth_rows = loader.save_breadth_features(
                breadth_df=breadth_df,
                timeframe=timeframe,
                mode=mode
            )
            b_min = str(breadth_df["feature_datetime"].min())[:10]
            b_max = str(breadth_df["feature_datetime"].max())[:10]
            print(f"✓ Market Breadth: {total_breadth_rows:>5} trading dates computed ({b_min} to {b_max})")
        else:
            total_breadth_rows = 0
            print("⚠️  No index feature data available for market breadth calculation.")

        # Commit transaction atomically
        conn.commit()
        elapsed = time.time() - start_time

        print("\n" + "=" * 75)
        print("Market Feature Store V1 Batch Generation Complete")
        print("=" * 75)
        print(f"Indexes Processed           : {processed_indexes} / {total_indexes}")
        print(f"Indexes Skipped             : {skipped_indexes}")
        print(f"Total Index Feature Rows    : {total_index_feature_rows:,}")
        print(f"Total Market Breadth Rows   : {total_breadth_rows:,}")
        print(f"Total Combined Feature Rows : {total_index_feature_rows + total_breadth_rows:,}")
        print(f"Execution Time              : {elapsed:.2f} seconds")
        print("=" * 75)

    except Exception as e:
        conn.rollback()
        print(f"\n❌ Error during market feature calculation: {e}", file=sys.stderr)
        raise
    finally:
        conn.close()


def main():
    timeframe = sys.argv[1] if len(sys.argv) > 1 else "1d"
    compute_all_market_features(timeframe=timeframe)


if __name__ == "__main__":
    main()
