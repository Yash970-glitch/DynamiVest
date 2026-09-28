"""
Unit Tests for Fundamental Feature Engine and Registry
"""

import numpy as np
import pandas as pd
from backend.features.fundamental.engine import FundamentalFeatureEngine
from backend.features.fundamental.registry import (
    FUNDAMENTAL_FEATURE_REGISTRY,
    get_fundamental_feature_names,
)


def test_fundamental_feature_registry_contains_37_features():
    names = get_fundamental_feature_names()
    assert len(names) == 37
    assert "revenue_qoq_growth" in names
    assert "revenue_yoy_growth" in names
    assert "revenue_ttm_growth" in names
    assert "gross_margin" in names
    assert "ebitda_margin" in names
    assert "roe" in names
    assert "roce" in names
    assert "debt_to_equity" in names
    assert "interest_coverage" in names
    assert "cfo_to_pat" in names
    assert "fcf" in names
    assert "asset_turnover" in names
    assert "receivable_days" in names


def test_fundamental_feature_engine_quarterly():
    # 8 quarterly mock records
    dates = pd.date_range("2024-03-31", periods=8, freq="QE")
    df_inc = pd.DataFrame({
        "company_id": [1] * 8,
        "period_type": ["quarterly"] * 8,
        "fiscal_year": [2024, 2025, 2025, 2025, 2025, 2026, 2026, 2026],
        "fiscal_quarter": ["Q4", "Q1", "Q2", "Q3", "Q4", "Q1", "Q2", "Q3"],
        "period_start": dates - pd.DateOffset(months=3),
        "period_end": dates,
        "result_date": dates + pd.DateOffset(days=30),
        "revenue_from_operations": [100.0, 110.0, 120.0, 130.0, 140.0, 150.0, 160.0, 170.0],
        "cost_of_materials_consumed": [30.0, 33.0, 36.0, 39.0, 42.0, 45.0, 48.0, 51.0],
        "purchases_of_stock_in_trade": [0.0] * 8,
        "changes_in_inventories": [0.0] * 8,
        "employee_benefit_expense": [20.0] * 8,
        "depreciation_and_amortisation": [5.0] * 8,
        "finance_costs": [2.0] * 8,
        "other_expenses": [10.0] * 8,
        "profit_before_tax": [33.0, 40.0, 47.0, 54.0, 61.0, 68.0, 75.0, 82.0],
        "tax_expense": [8.0, 10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 22.0],
        "eps": [2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 5.5, 6.0],
    })

    df_bal = pd.DataFrame()
    df_cf = pd.DataFrame()

    features = FundamentalFeatureEngine.compute_quarterly_features(df_inc, df_bal, df_cf)

    assert len(features) == 8
    # QoQ Growth on 2nd quarter: (110 - 100)/100 = 10%
    assert np.isclose(features["revenue_qoq_growth"].iloc[1], 0.10)
    # YoY Growth on 5th quarter (Q4 vs Q4): (140 - 100)/100 = 40%
    assert np.isclose(features["revenue_yoy_growth"].iloc[4], 0.40)
    # Gross margin: (100 - 30)/100 = 70%
    assert np.isclose(features["gross_margin"].iloc[0], 0.70)
