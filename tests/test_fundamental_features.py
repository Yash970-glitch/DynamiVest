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


def test_fundamental_feature_registry_contains_54_features():
    names = get_fundamental_feature_names()
    assert len(names) == 54
    assert "revenue_qoq_growth" in names
    assert "revenue_yoy_growth" in names
    assert "revenue_ttm_growth" in names
    assert "gross_margin" in names
    assert "ebitda_margin" in names
    assert "roe" in names
    assert "roce" in names
    assert "roic" in names
    assert "quick_ratio" in names
    assert "cash_ratio" in names
    assert "debt_to_assets" in names
    assert "cash_conversion_cycle" in names
    assert "fcf_margin" in names
    assert "pe_ratio" in names
    assert "pb_ratio" in names
    assert "ps_ratio" in names
    assert "ev_to_ebitda" in names
    assert "ev_to_ebit" in names
    assert "ev_to_sales" in names
    assert "earnings_yield" in names
    assert "fcf_yield" in names
    assert "dividend_yield" in names
    assert "dividend_payout_ratio" in names
    assert "peg_ratio" in names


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
        "diluted_outstanding_shares": [10.0] * 8,
    })

    df_bal = pd.DataFrame({
        "company_id": [1] * 8,
        "period_type": ["quarterly"] * 8,
        "fiscal_year": [2024, 2025, 2025, 2025, 2025, 2026, 2026, 2026],
        "fiscal_quarter": ["Q4", "Q1", "Q2", "Q3", "Q4", "Q1", "Q2", "Q3"],
        "period_start": dates - pd.DateOffset(months=3),
        "period_end": dates,
        "total_assets": [500.0] * 8,
        "total_equity": [300.0] * 8,
        "borrowings_current": [50.0] * 8,
        "borrowings_noncurrent": [50.0] * 8,
        "cash_and_cash_equivalents": [50.0] * 8,
        "other_bank_balances": [10.0] * 8,
        "current_investments": [0.0] * 8,
        "current_assets": [200.0] * 8,
        "current_liabilities": [100.0] * 8,
        "inventories": [40.0] * 8,
        "trade_receivables_current": [50.0] * 8,
        "trade_payables_current": [30.0] * 8,
    })

    df_cf = pd.DataFrame({
        "company_id": [1] * 8,
        "period_type": ["quarterly"] * 8,
        "fiscal_year": [2024, 2025, 2025, 2025, 2025, 2026, 2026, 2026],
        "fiscal_quarter": ["Q4", "Q1", "Q2", "Q3", "Q4", "Q1", "Q2", "Q3"],
        "period_start": dates - pd.DateOffset(months=3),
        "period_end": dates,
        "cash_flows_from_operating_activities": [25.0] * 8,
        "purchase_of_fixed_intangible_assets": [5.0] * 8,
        "dividend_paid": [2.0] * 8,
    })

    df_prices = pd.DataFrame({
        "timestamp": dates + pd.DateOffset(days=30),
        "close": [50.0, 55.0, 60.0, 65.0, 70.0, 75.0, 80.0, 85.0],
    })

    features = FundamentalFeatureEngine.compute_quarterly_features(df_inc, df_bal, df_cf, df_prices=df_prices)

    assert len(features) == 8
    # QoQ Growth on 2nd quarter: (110 - 100)/100 = 10%
    assert np.isclose(features["revenue_qoq_growth"].iloc[1], 0.10)
    # YoY Growth on 5th quarter (Q4 vs Q4): (140 - 100)/100 = 40%
    assert np.isclose(features["revenue_yoy_growth"].iloc[4], 0.40)
    # Gross margin: (100 - 30)/100 = 70%
    assert np.isclose(features["gross_margin"].iloc[0], 0.70)
    # Quick ratio: (200 - 40)/100 = 1.6
    assert np.isclose(features["quick_ratio"].iloc[0], 1.60)
    # Cash ratio: (50 + 10)/100 = 0.60
    assert np.isclose(features["cash_ratio"].iloc[0], 0.60)
    # Debt to Assets: 100 / 500 = 0.20
    assert np.isclose(features["debt_to_assets"].iloc[0], 0.20)
    # P/B ratio: Market Cap = 50 * 10 = 500, Equity = 300 => 500/300 = 1.666667
    assert np.isclose(features["pb_ratio"].iloc[0], 500.0 / 300.0)


def test_fundamental_feature_engine_annual():
    dates = pd.date_range("2020-03-31", periods=4, freq="YE")
    df_inc = pd.DataFrame({
        "company_id": [1] * 4,
        "period_type": ["annual"] * 4,
        "fiscal_year": [2021, 2022, 2023, 2024],
        "fiscal_quarter": [None] * 4,
        "period_start": dates - pd.DateOffset(years=1),
        "period_end": dates,
        "result_date": dates + pd.DateOffset(days=30),
        "revenue_from_operations": [1000.0, 1200.0, 1400.0, 1600.0],
        "cost_of_materials_consumed": [300.0, 360.0, 420.0, 480.0],
        "purchases_of_stock_in_trade": [0.0] * 4,
        "changes_in_inventories": [0.0] * 4,
        "employee_benefit_expense": [200.0] * 4,
        "depreciation_and_amortisation": [50.0] * 4,
        "finance_costs": [20.0] * 4,
        "other_expenses": [100.0] * 4,
        "profit_before_tax": [330.0, 470.0, 610.0, 750.0],
        "tax_expense": [80.0, 115.0, 150.0, 185.0],
        "eps": [25.0, 35.5, 46.0, 56.5],
        "diluted_outstanding_shares": [10.0] * 4,
    })

    df_bal = pd.DataFrame({
        "company_id": [1] * 4,
        "period_type": ["annual"] * 4,
        "fiscal_year": [2021, 2022, 2023, 2024],
        "fiscal_quarter": [None] * 4,
        "period_start": dates - pd.DateOffset(years=1),
        "period_end": dates,
        "total_assets": [5000.0] * 4,
        "total_equity": [3000.0] * 4,
        "borrowings_current": [200.0] * 4,
        "borrowings_noncurrent": [300.0] * 4,
        "cash_and_cash_equivalents": [400.0] * 4,
        "other_bank_balances": [100.0] * 4,
        "current_investments": [0.0] * 4,
        "current_assets": [2000.0] * 4,
        "current_liabilities": [1000.0] * 4,
        "inventories": [400.0] * 4,
        "trade_receivables_current": [500.0] * 4,
        "trade_payables_current": [300.0] * 4,
    })

    df_cf = pd.DataFrame({
        "company_id": [1] * 4,
        "period_type": ["annual"] * 4,
        "fiscal_year": [2021, 2022, 2023, 2024],
        "fiscal_quarter": [None] * 4,
        "period_start": dates - pd.DateOffset(years=1),
        "period_end": dates,
        "cash_flows_from_operating_activities": [250.0] * 4,
        "purchase_of_fixed_intangible_assets": [50.0] * 4,
        "dividend_paid": [20.0] * 4,
    })

    df_prices = pd.DataFrame({
        "timestamp": dates + pd.DateOffset(days=30),
        "close": [500.0, 600.0, 700.0, 800.0],
    })

    features = FundamentalFeatureEngine.compute_annual_features(df_inc, df_bal, df_cf, df_prices=df_prices)

    assert len(features) == 4
    # YoY Growth: (1200 - 1000)/1000 = 20%
    assert np.isclose(features["revenue_yoy_growth"].iloc[1], 0.20)
    # Gross Margin: (1000 - 300)/1000 = 70%
    assert np.isclose(features["gross_margin"].iloc[0], 0.70)
    # ROE: (330 - 80) / 3000 = 250 / 3000 = 0.083333
    assert np.isclose(features["roe"].iloc[0], 250.0 / 3000.0)
    # Quick Ratio: (2000 - 400)/1000 = 1.6
    assert np.isclose(features["quick_ratio"].iloc[0], 1.60)
    # P/E Ratio: 500 / 25 = 20.0
    assert np.isclose(features["pe_ratio"].iloc[0], 20.0)


