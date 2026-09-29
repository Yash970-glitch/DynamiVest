"""
Fundamental Feature Engine

Vectorized calculation engine for the 54 approved Fundamental Features across 7 groups:
Growth, Profitability, Liquidity, Solvency & Leverage, Operating Efficiency,
Cash Flow Quality, and Valuation / Market-Based Ratios.

Computes metrics with zero lookahead bias, strict financial accounting rules,
and point-in-time market valuation alignment.
"""

from typing import Optional
import numpy as np
import pandas as pd


class FundamentalFeatureEngine:
    """
    Computes deterministic fundamental features from financial statement DataFrames
    and point-in-time market price history.
    """

    @classmethod
    def compute_all_features(
        cls,
        df_income: pd.DataFrame,
        df_balance: pd.DataFrame,
        df_cashflow: pd.DataFrame,
        df_prices: Optional[pd.DataFrame] = None,
        calculation_version: str = "v1"
    ) -> pd.DataFrame:
        """
        Compute fundamental features for both quarterly and annual periods.
        Returns a combined DataFrame ready for storage in fundamental_features table.
        """
        results = []

        # 1. Compute Quarterly Features
        df_q = cls.compute_quarterly_features(
            df_income=df_income,
            df_balance=df_balance,
            df_cashflow=df_cashflow,
            df_prices=df_prices,
            calculation_version=calculation_version
        )
        if not df_q.empty:
            results.append(df_q)

        # 2. Compute Annual Features
        df_a = cls.compute_annual_features(
            df_income=df_income,
            df_balance=df_balance,
            df_cashflow=df_cashflow,
            df_prices=df_prices,
            calculation_version=calculation_version
        )
        if not df_a.empty:
            results.append(df_a)

        if not results:
            return pd.DataFrame()

        combined = pd.concat(results, ignore_index=True)
        return combined

    @classmethod
    def _match_point_in_time_prices(
        cls,
        statements_df: pd.DataFrame,
        df_prices: Optional[pd.DataFrame] = None,
    ) -> pd.Series:
        """
        Match each financial statement row with the closest historical close price
        on or immediately prior to COALESCE(result_date, period_end).
        """
        if df_prices is None or df_prices.empty or statements_df.empty:
            return pd.Series(np.nan, index=statements_df.index)

        prices = df_prices.copy()
        date_col = next((c for c in ["candle_datetime", "timestamp", "date", "price_date"] if c in prices.columns), None)
        price_col = next((c for c in ["close_price", "close", "price"] if c in prices.columns), None)

        if not date_col or not price_col:
            return pd.Series(np.nan, index=statements_df.index)

        prices["_matched_date"] = pd.to_datetime(prices[date_col]).dt.date
        prices = prices.sort_values("_matched_date").drop_duplicates(subset=["_matched_date"], keep="last")

        stmt_dates = pd.to_datetime(
            statements_df["result_date"].fillna(statements_df["period_end"])
        ).dt.date

        matched_prices = []
        for target_date in stmt_dates:
            prior_prices = prices[prices["_matched_date"] <= target_date]
            if not prior_prices.empty:
                matched_prices.append(float(prior_prices.iloc[-1][price_col]))
            else:
                matched_prices.append(np.nan)

        return pd.Series(matched_prices, index=statements_df.index, dtype=float)

    @classmethod
    def compute_quarterly_features(
        cls,
        df_income: pd.DataFrame,
        df_balance: pd.DataFrame,
        df_cashflow: pd.DataFrame,
        df_prices: Optional[pd.DataFrame] = None,
        calculation_version: str = "v1"
    ) -> pd.DataFrame:
        """Compute quarterly fundamental features with TTM and point-in-time valuation."""
        if df_income.empty:
            return pd.DataFrame()

        inc_q = df_income[df_income["period_type"] == "quarterly"].copy()
        if inc_q.empty:
            return pd.DataFrame()

        inc_q = inc_q.sort_values("period_end").reset_index(drop=True)

        rev = inc_q["revenue_from_operations"].astype(float)

        mat = inc_q.get("cost_of_materials_consumed", pd.Series(0, index=inc_q.index)).fillna(0).astype(float)
        stock = inc_q.get("purchases_of_stock_in_trade", pd.Series(0, index=inc_q.index)).fillna(0).astype(float)
        inv_chg = inc_q.get("changes_in_inventories", pd.Series(0, index=inc_q.index)).fillna(0).astype(float)
        cogs = mat + stock + inv_chg
        gross_profit = rev - cogs

        fin = inc_q.get("finance_costs", pd.Series(0, index=inc_q.index)).fillna(0).astype(float)
        dep = inc_q.get("depreciation_and_amortisation", pd.Series(0, index=inc_q.index)).fillna(0).astype(float)
        pbt = inc_q["profit_before_tax"].astype(float)
        tax = inc_q.get("tax_expense", pd.Series(0, index=inc_q.index)).fillna(0).astype(float)

        ebit = pbt + fin
        ebitda = ebit + dep
        pat = pbt - tax
        eps = inc_q["eps"].astype(float) if "eps" in inc_q.columns else pd.Series(np.nan, index=inc_q.index)
        shares = inc_q["diluted_outstanding_shares"].astype(float) if "diluted_outstanding_shares" in inc_q.columns else pd.Series(np.nan, index=inc_q.index)

        res = pd.DataFrame()
        res["company_id"] = inc_q["company_id"]
        res["period_type"] = "quarterly"
        res["fiscal_year"] = inc_q.get("fiscal_year", np.nan)
        res["fiscal_quarter"] = inc_q.get("fiscal_quarter", np.nan)
        res["period_start_date"] = inc_q["period_start"]
        res["period_end_date"] = inc_q["period_end"]
        res["result_date"] = inc_q.get("result_date", np.nan)

        # ----------------------------------------------------
        # A. Growth Features (15)
        # ----------------------------------------------------
        res["revenue_qoq_growth"] = cls._safe_growth(rev, rev.shift(1))
        res["revenue_yoy_growth"] = cls._safe_growth(rev, rev.shift(4))

        res["ebitda_qoq_growth"] = cls._safe_growth(ebitda, ebitda.shift(1))
        res["ebitda_yoy_growth"] = cls._safe_growth(ebitda, ebitda.shift(4))

        res["ebit_qoq_growth"] = cls._safe_growth(ebit, ebit.shift(1))
        res["ebit_yoy_growth"] = cls._safe_growth(ebit, ebit.shift(4))

        res["pat_qoq_growth"] = cls._safe_growth(pat, pat.shift(1))
        res["pat_yoy_growth"] = cls._safe_growth(pat, pat.shift(4))

        res["eps_qoq_growth"] = cls._safe_growth(eps, eps.shift(1))
        res["eps_yoy_growth"] = cls._safe_growth(eps, eps.shift(4))

        # TTM Sums (Rolling 4 quarters)
        rev_ttm = rev.rolling(4, min_periods=4).sum()
        ebitda_ttm = ebitda.rolling(4, min_periods=4).sum()
        ebit_ttm = ebit.rolling(4, min_periods=4).sum()
        pbt_ttm = pbt.rolling(4, min_periods=4).sum()
        tax_ttm = tax.rolling(4, min_periods=4).sum()
        pat_ttm = pat.rolling(4, min_periods=4).sum()
        eps_ttm = eps.rolling(4, min_periods=4).sum()

        res["revenue_ttm_growth"] = cls._safe_growth(rev_ttm, rev_ttm.shift(4))
        res["ebitda_ttm_growth"] = cls._safe_growth(ebitda_ttm, ebitda_ttm.shift(4))
        res["ebit_ttm_growth"] = cls._safe_growth(ebit_ttm, ebit_ttm.shift(4))
        res["pat_ttm_growth"] = cls._safe_growth(pat_ttm, pat_ttm.shift(4))
        res["eps_ttm_growth"] = cls._safe_growth(eps_ttm, eps_ttm.shift(4))

        # ----------------------------------------------------
        # B. Profitability Features (8)
        # ----------------------------------------------------
        res["gross_margin"] = cls._safe_div(gross_profit, rev)
        res["ebitda_margin"] = cls._safe_div(ebitda, rev)
        res["ebit_margin"] = cls._safe_div(ebit, rev)
        res["pat_margin"] = cls._safe_div(pat, rev)

        # Merge Balance Sheet & Cash Flow if available
        bal_q = df_balance[df_balance["period_type"] == "quarterly"].copy() if (not df_balance.empty and "period_type" in df_balance.columns) else pd.DataFrame()
        cf_q = df_cashflow[df_cashflow["period_type"] == "quarterly"].copy() if (not df_cashflow.empty and "period_type" in df_cashflow.columns) else pd.DataFrame()

        merged = res.copy()
        if not bal_q.empty:
            merged = merged.merge(bal_q, left_on=["company_id", "period_end_date"], right_on=["company_id", "period_end"], how="left")
        if not cf_q.empty:
            merged = merged.merge(cf_q, left_on=["company_id", "period_end_date"], right_on=["company_id", "period_end"], how="left")

        # Balance Sheet items
        tot_eq = merged["total_equity"].astype(float) if "total_equity" in merged.columns else pd.Series(np.nan, index=merged.index)
        tot_assets = merged["total_assets"].astype(float) if "total_assets" in merged.columns else pd.Series(np.nan, index=merged.index)
        curr_assets = merged["current_assets"].astype(float) if "current_assets" in merged.columns else pd.Series(np.nan, index=merged.index)
        curr_liab = merged["current_liabilities"].astype(float) if "current_liabilities" in merged.columns else pd.Series(np.nan, index=merged.index)
        inventories = merged["inventories"].fillna(0).astype(float) if "inventories" in merged.columns else pd.Series(0, index=merged.index)
        receivables = merged["trade_receivables_current"].astype(float) if "trade_receivables_current" in merged.columns else pd.Series(np.nan, index=merged.index)
        payables = merged["trade_payables_current"].astype(float) if "trade_payables_current" in merged.columns else pd.Series(np.nan, index=merged.index)

        # Total Debt: 0 if debt-free and balance sheet is filed
        b_cur = merged["borrowings_current"].fillna(0).astype(float) if "borrowings_current" in merged.columns else pd.Series(0, index=merged.index)
        b_non = merged["borrowings_noncurrent"].fillna(0).astype(float) if "borrowings_noncurrent" in merged.columns else pd.Series(0, index=merged.index)
        tot_debt = (b_cur + b_non).where(tot_eq.notna(), np.nan)

        # Total Cash: Cash + Bank + Current Investments
        cash_eq = merged["cash_and_cash_equivalents"].fillna(0).astype(float) if "cash_and_cash_equivalents" in merged.columns else pd.Series(0, index=merged.index)
        bank_bal = merged["other_bank_balances"].fillna(0).astype(float) if "other_bank_balances" in merged.columns else pd.Series(0, index=merged.index)
        curr_inv = merged["current_investments"].fillna(0).astype(float) if "current_investments" in merged.columns else pd.Series(0, index=merged.index)
        tot_cash = (cash_eq + bank_bal + curr_inv).where(tot_eq.notna(), np.nan)

        net_debt = tot_debt - tot_cash
        cap_employed = tot_assets - curr_liab
        inv_capital = (tot_eq + tot_debt - tot_cash).where(tot_eq.notna(), np.nan)

        # Effective Tax Rate for NOPAT
        eff_tax_q = (tax_ttm / pbt_ttm).clip(lower=0.0, upper=0.35).fillna(0.25)
        nopat_ttm = ebit_ttm * (1.0 - eff_tax_q)

        # Return Ratios (Quarterly Annualized via TTM)
        res["roe"] = cls._safe_div(pat_ttm, tot_eq)
        res["roce"] = cls._safe_div(ebit_ttm, cap_employed)
        res["roa"] = cls._safe_div(pat_ttm, tot_assets)
        has_inv_cap = inv_capital.notna() & (inv_capital > 0)
        res["roic"] = cls._safe_div(nopat_ttm, inv_capital).where(has_inv_cap, np.nan)

        # ----------------------------------------------------
        # C. Liquidity & Solvency Features (8)
        # ----------------------------------------------------
        res["current_ratio"] = cls._safe_div(curr_assets, curr_liab)
        quick_assets = curr_assets - inventories
        res["quick_ratio"] = cls._safe_div(quick_assets, curr_liab)
        res["cash_ratio"] = cls._safe_div(tot_cash, curr_liab)

        res["debt_to_equity"] = cls._safe_div(tot_debt, tot_eq)
        res["debt_to_assets"] = cls._safe_div(tot_debt, tot_assets)
        res["net_debt_to_ebitda"] = cls._safe_div(net_debt, ebitda_ttm)
        has_fin_cost = inc_q.get("finance_costs", pd.Series(0, index=inc_q.index)).notna() & (fin > 0)
        res["interest_coverage"] = cls._safe_div(ebit, fin).where(has_fin_cost, np.nan)
        has_debt = tot_debt.notna() & (tot_debt > 0)
        res["cash_to_debt"] = cls._safe_div(tot_cash, tot_debt).where(has_debt, np.nan)

        # ----------------------------------------------------
        # D. Cash Flow Quality Features (7)
        # ----------------------------------------------------
        cfo = merged["cash_flows_from_operating_activities"].astype(float) if "cash_flows_from_operating_activities" in merged.columns else pd.Series(np.nan, index=merged.index)
        capex = merged["purchase_of_fixed_intangible_assets"].fillna(0).astype(float) if "purchase_of_fixed_intangible_assets" in merged.columns else pd.Series(0, index=merged.index)
        capex = capex.abs()
        fcf = (cfo - capex).where(cfo.notna(), np.nan)

        res["cfo_to_pat"] = cls._safe_div(cfo, pat)
        res["fcf"] = fcf
        res["fcf_to_pat"] = cls._safe_div(fcf, pat)
        res["cfo_margin"] = cls._safe_div(cfo, rev)
        res["fcf_margin"] = cls._safe_div(fcf, rev)
        res["cfo_yoy_growth"] = cls._safe_growth(cfo, cfo.shift(4))
        res["fcf_yoy_growth"] = cls._safe_growth(fcf, fcf.shift(4))

        # ----------------------------------------------------
        # E. Operating Efficiency Features (5)
        # ----------------------------------------------------
        res["asset_turnover"] = cls._safe_div(rev_ttm, tot_assets)
        dso = cls._safe_div(receivables * 365.0, rev_ttm)
        cogs_ttm = cogs.rolling(4, min_periods=4).sum()
        dio = cls._safe_div(inventories * 365.0, cogs_ttm, min_denom=1.0)
        dpo = cls._safe_div(payables * 365.0, cogs_ttm, min_denom=1.0)

        res["receivable_days"] = dso
        res["inventory_days"] = dio
        res["payable_days"] = dpo
        # Cash Conversion Cycle (DSO + DIO - DPO)
        dio_clean = dio.fillna(0.0)
        dpo_clean = dpo.fillna(0.0)
        res["cash_conversion_cycle"] = (dso + dio_clean - dpo_clean).where(dso.notna(), np.nan)

        # ----------------------------------------------------
        # F. Valuation & Market-Based Ratios (11)
        # ----------------------------------------------------
        pit_price = cls._match_point_in_time_prices(inc_q, df_prices)
        mcap = pit_price * shares
        ev = mcap + net_debt

        # P/E Ratio (Price / TTM EPS)
        has_pos_eps = eps_ttm.notna() & (eps_ttm > 0)
        res["pe_ratio"] = cls._safe_div(pit_price, eps_ttm).where(has_pos_eps, np.nan)

        # P/B Ratio (Mcap / Equity)
        has_pos_eq = tot_eq.notna() & (tot_eq > 0)
        res["pb_ratio"] = cls._safe_div(mcap, tot_eq).where(has_pos_eq, np.nan)

        # P/S Ratio (Mcap / TTM Revenue)
        res["ps_ratio"] = cls._safe_div(mcap, rev_ttm)

        # EV / EBITDA, EV / EBIT, EV / Sales
        has_pos_ebitda = ebitda_ttm.notna() & (ebitda_ttm > 0)
        res["ev_to_ebitda"] = cls._safe_div(ev, ebitda_ttm).where(has_pos_ebitda, np.nan)

        has_pos_ebit = ebit_ttm.notna() & (ebit_ttm > 0)
        res["ev_to_ebit"] = cls._safe_div(ev, ebit_ttm).where(has_pos_ebit, np.nan)
        res["ev_to_sales"] = cls._safe_div(ev, rev_ttm)

        # Earnings Yield (1 / PE = TTM EPS / Price)
        res["earnings_yield"] = cls._safe_div(eps_ttm, pit_price).where(has_pos_eps, np.nan)

        # FCF Yield (TTM FCF / Mcap)
        fcf_ttm = fcf.rolling(4, min_periods=4).sum()
        res["fcf_yield"] = cls._safe_div(fcf_ttm, mcap)

        # Dividend Yield & Payout Ratio
        div_paid = merged["dividends_paid_financing"].fillna(0).astype(float).abs() if "dividends_paid_financing" in merged.columns else pd.Series(0, index=merged.index)
        div_paid_ttm = div_paid.rolling(4, min_periods=4).sum()
        res["dividend_yield"] = cls._safe_div(div_paid_ttm, mcap).where(mcap.notna() & (mcap > 0), np.nan)
        has_pos_pat = pat_ttm.notna() & (pat_ttm > 0)
        res["dividend_payout_ratio"] = cls._safe_div(div_paid_ttm, pat_ttm).where(has_pos_pat, np.nan)

        # PEG Ratio (PE / (PAT Growth * 100))
        pat_growth_pct = res["pat_ttm_growth"] * 100.0
        has_pos_growth = pat_growth_pct.notna() & (pat_growth_pct > 0)
        res["peg_ratio"] = cls._safe_div(res["pe_ratio"], pat_growth_pct).where(has_pos_growth, np.nan)

        res["calculation_version"] = calculation_version
        return cls._clean_and_round(res)

    @classmethod
    def compute_annual_features(
        cls,
        df_income: pd.DataFrame,
        df_balance: pd.DataFrame,
        df_cashflow: pd.DataFrame,
        df_prices: Optional[pd.DataFrame] = None,
        calculation_version: str = "v1"
    ) -> pd.DataFrame:
        """Compute annual FY fundamental features with point-in-time valuation."""
        if df_income.empty:
            return pd.DataFrame()

        inc_a = df_income[df_income["period_type"] == "annual"].copy()
        if inc_a.empty:
            return pd.DataFrame()

        inc_a = inc_a.sort_values("period_end").reset_index(drop=True)

        rev = inc_a["revenue_from_operations"].astype(float)

        mat = inc_a.get("cost_of_materials_consumed", pd.Series(0, index=inc_a.index)).fillna(0).astype(float)
        stock = inc_a.get("purchases_of_stock_in_trade", pd.Series(0, index=inc_a.index)).fillna(0).astype(float)
        inv_chg = inc_a.get("changes_in_inventories", pd.Series(0, index=inc_a.index)).fillna(0).astype(float)
        cogs = mat + stock + inv_chg
        gross_profit = rev - cogs

        fin = inc_a.get("finance_costs", pd.Series(0, index=inc_a.index)).fillna(0).astype(float)
        dep = inc_a.get("depreciation_and_amortisation", pd.Series(0, index=inc_a.index)).fillna(0).astype(float)
        pbt = inc_a["profit_before_tax"].astype(float)
        tax = inc_a.get("tax_expense", pd.Series(0, index=inc_a.index)).fillna(0).astype(float)

        ebit = pbt + fin
        ebitda = ebit + dep
        pat = pbt - tax
        eps = inc_a["eps"].astype(float) if "eps" in inc_a.columns else pd.Series(np.nan, index=inc_a.index)
        shares = inc_a["diluted_outstanding_shares"].astype(float) if "diluted_outstanding_shares" in inc_a.columns else pd.Series(np.nan, index=inc_a.index)

        res = pd.DataFrame()
        res["company_id"] = inc_a["company_id"]
        res["period_type"] = "annual"
        res["fiscal_year"] = inc_a.get("fiscal_year", np.nan)
        res["fiscal_quarter"] = "FY"
        res["period_start_date"] = inc_a["period_start"]
        res["period_end_date"] = inc_a["period_end"]
        res["result_date"] = inc_a.get("result_date", np.nan)

        # ----------------------------------------------------
        # A. Growth Features (15)
        # ----------------------------------------------------
        res["revenue_qoq_growth"] = np.nan
        res["revenue_yoy_growth"] = cls._safe_growth(rev, rev.shift(1))
        res["revenue_ttm_growth"] = np.nan

        res["ebitda_qoq_growth"] = np.nan
        res["ebitda_yoy_growth"] = cls._safe_growth(ebitda, ebitda.shift(1))
        res["ebitda_ttm_growth"] = np.nan

        res["ebit_qoq_growth"] = np.nan
        res["ebit_yoy_growth"] = cls._safe_growth(ebit, ebit.shift(1))
        res["ebit_ttm_growth"] = np.nan

        res["pat_qoq_growth"] = np.nan
        res["pat_yoy_growth"] = cls._safe_growth(pat, pat.shift(1))
        res["pat_ttm_growth"] = np.nan

        res["eps_qoq_growth"] = np.nan
        res["eps_yoy_growth"] = cls._safe_growth(eps, eps.shift(1))
        res["eps_ttm_growth"] = np.nan

        # ----------------------------------------------------
        # B. Profitability Features (8)
        # ----------------------------------------------------
        res["gross_margin"] = cls._safe_div(gross_profit, rev)
        res["ebitda_margin"] = cls._safe_div(ebitda, rev)
        res["ebit_margin"] = cls._safe_div(ebit, rev)
        res["pat_margin"] = cls._safe_div(pat, rev)

        # Merge Annual Balance Sheet & Cash Flow
        bal_a = df_balance[df_balance["period_type"] == "annual"].copy() if (not df_balance.empty and "period_type" in df_balance.columns) else pd.DataFrame()
        cf_a = df_cashflow[df_cashflow["period_type"] == "annual"].copy() if (not df_cashflow.empty and "period_type" in df_cashflow.columns) else pd.DataFrame()

        merged = res.copy()
        if not bal_a.empty:
            merged = merged.merge(bal_a, left_on=["company_id", "period_end_date"], right_on=["company_id", "period_end"], how="left")
        if not cf_a.empty:
            merged = merged.merge(cf_a, left_on=["company_id", "period_end_date"], right_on=["company_id", "period_end"], how="left")

        # Balance Sheet & Average Items
        tot_eq = merged["total_equity"].astype(float) if "total_equity" in merged.columns else pd.Series(np.nan, index=merged.index)
        avg_eq = (tot_eq + tot_eq.shift(1)) / 2.0
        avg_eq = avg_eq.fillna(tot_eq)

        tot_assets = merged["total_assets"].astype(float) if "total_assets" in merged.columns else pd.Series(np.nan, index=merged.index)
        avg_assets = (tot_assets + tot_assets.shift(1)) / 2.0
        avg_assets = avg_assets.fillna(tot_assets)

        curr_assets = merged["current_assets"].astype(float) if "current_assets" in merged.columns else pd.Series(np.nan, index=merged.index)
        curr_liab = merged["current_liabilities"].astype(float) if "current_liabilities" in merged.columns else pd.Series(np.nan, index=merged.index)
        avg_curr_liab = (curr_liab + curr_liab.shift(1)) / 2.0
        avg_curr_liab = avg_curr_liab.fillna(curr_liab)

        inventories = merged["inventories"].fillna(0).astype(float) if "inventories" in merged.columns else pd.Series(0, index=merged.index)
        receivables = merged["trade_receivables_current"].astype(float) if "trade_receivables_current" in merged.columns else pd.Series(np.nan, index=merged.index)
        payables = merged["trade_payables_current"].astype(float) if "trade_payables_current" in merged.columns else pd.Series(np.nan, index=merged.index)

        cap_employed = tot_assets - curr_liab
        avg_cap_employed = avg_assets - avg_curr_liab

        # Total Debt: 0 if debt-free and balance sheet is filed
        b_cur = merged["borrowings_current"].fillna(0).astype(float) if "borrowings_current" in merged.columns else pd.Series(0, index=merged.index)
        b_non = merged["borrowings_noncurrent"].fillna(0).astype(float) if "borrowings_noncurrent" in merged.columns else pd.Series(0, index=merged.index)
        tot_debt = (b_cur + b_non).where(tot_eq.notna(), np.nan)

        # Total Cash: Cash + Bank + Current Investments
        cash_eq = merged["cash_and_cash_equivalents"].fillna(0).astype(float) if "cash_and_cash_equivalents" in merged.columns else pd.Series(0, index=merged.index)
        bank_bal = merged["other_bank_balances"].fillna(0).astype(float) if "other_bank_balances" in merged.columns else pd.Series(0, index=merged.index)
        curr_inv = merged["current_investments"].fillna(0).astype(float) if "current_investments" in merged.columns else pd.Series(0, index=merged.index)
        tot_cash = (cash_eq + bank_bal + curr_inv).where(tot_eq.notna(), np.nan)

        net_debt = tot_debt - tot_cash
        inv_capital = (tot_eq + tot_debt - tot_cash).where(tot_eq.notna(), np.nan)

        # Effective Tax Rate for NOPAT
        eff_tax_a = (tax / pbt).clip(lower=0.0, upper=0.35).fillna(0.25)
        nopat = ebit * (1.0 - eff_tax_a)

        # Return Ratios
        res["roe"] = cls._safe_div(pat, avg_eq)
        res["roce"] = cls._safe_div(ebit, avg_cap_employed)
        res["roa"] = cls._safe_div(pat, avg_assets)
        has_inv_cap = inv_capital.notna() & (inv_capital > 0)
        res["roic"] = cls._safe_div(nopat, inv_capital).where(has_inv_cap, np.nan)

        # ----------------------------------------------------
        # C. Liquidity & Solvency Features (8)
        # ----------------------------------------------------
        res["current_ratio"] = cls._safe_div(curr_assets, curr_liab)
        quick_assets = curr_assets - inventories
        res["quick_ratio"] = cls._safe_div(quick_assets, curr_liab)
        res["cash_ratio"] = cls._safe_div(tot_cash, curr_liab)

        res["debt_to_equity"] = cls._safe_div(tot_debt, tot_eq)
        res["debt_to_assets"] = cls._safe_div(tot_debt, tot_assets)
        res["net_debt_to_ebitda"] = cls._safe_div(net_debt, ebitda)
        has_fin_cost = inc_a.get("finance_costs", pd.Series(0, index=inc_a.index)).notna() & (fin > 0)
        res["interest_coverage"] = cls._safe_div(ebit, fin).where(has_fin_cost, np.nan)
        has_debt = tot_debt.notna() & (tot_debt > 0)
        res["cash_to_debt"] = cls._safe_div(tot_cash, tot_debt).where(has_debt, np.nan)

        # ----------------------------------------------------
        # D. Cash Flow Quality Features (7)
        # ----------------------------------------------------
        cfo = merged["cash_flows_from_operating_activities"].astype(float) if "cash_flows_from_operating_activities" in merged.columns else pd.Series(np.nan, index=merged.index)
        capex = merged["purchase_of_fixed_intangible_assets"].fillna(0).astype(float) if "purchase_of_fixed_intangible_assets" in merged.columns else pd.Series(0, index=merged.index)
        capex = capex.abs()
        fcf = (cfo - capex).where(cfo.notna(), np.nan)

        res["cfo_to_pat"] = cls._safe_div(cfo, pat)
        res["fcf"] = fcf
        res["fcf_to_pat"] = cls._safe_div(fcf, pat)
        res["cfo_margin"] = cls._safe_div(cfo, rev)
        res["fcf_margin"] = cls._safe_div(fcf, rev)
        res["cfo_yoy_growth"] = cls._safe_growth(cfo, cfo.shift(1))
        res["fcf_yoy_growth"] = cls._safe_growth(fcf, fcf.shift(1))

        # ----------------------------------------------------
        # E. Operating Efficiency Features (5)
        # ----------------------------------------------------
        avg_rec = (receivables + receivables.shift(1)) / 2.0
        avg_rec = avg_rec.fillna(receivables)

        avg_inv = (inventories + inventories.shift(1)) / 2.0
        avg_inv = avg_inv.fillna(inventories)

        avg_pay = (payables + payables.shift(1)) / 2.0
        avg_pay = avg_pay.fillna(payables)

        res["asset_turnover"] = cls._safe_div(rev, avg_assets)
        dso = cls._safe_div(avg_rec * 365.0, rev)
        dio = cls._safe_div(avg_inv * 365.0, cogs, min_denom=1.0)
        dpo = cls._safe_div(avg_pay * 365.0, cogs, min_denom=1.0)

        res["receivable_days"] = dso
        res["inventory_days"] = dio
        res["payable_days"] = dpo
        dio_clean = dio.fillna(0.0)
        dpo_clean = dpo.fillna(0.0)
        res["cash_conversion_cycle"] = (dso + dio_clean - dpo_clean).where(dso.notna(), np.nan)

        # ----------------------------------------------------
        # F. Valuation & Market-Based Ratios (11)
        # ----------------------------------------------------
        pit_price = cls._match_point_in_time_prices(inc_a, df_prices)
        mcap = pit_price * shares
        ev = mcap + net_debt

        # P/E Ratio (Price / EPS)
        has_pos_eps = eps.notna() & (eps > 0)
        res["pe_ratio"] = cls._safe_div(pit_price, eps).where(has_pos_eps, np.nan)

        # P/B Ratio (Mcap / Equity)
        has_pos_eq = tot_eq.notna() & (tot_eq > 0)
        res["pb_ratio"] = cls._safe_div(mcap, tot_eq).where(has_pos_eq, np.nan)

        # P/S Ratio (Mcap / Revenue)
        res["ps_ratio"] = cls._safe_div(mcap, rev)

        # EV / EBITDA, EV / EBIT, EV / Sales
        has_pos_ebitda = ebitda.notna() & (ebitda > 0)
        res["ev_to_ebitda"] = cls._safe_div(ev, ebitda).where(has_pos_ebitda, np.nan)

        has_pos_ebit = ebit.notna() & (ebit > 0)
        res["ev_to_ebit"] = cls._safe_div(ev, ebit).where(has_pos_ebit, np.nan)
        res["ev_to_sales"] = cls._safe_div(ev, rev)

        # Earnings Yield (1 / PE = EPS / Price)
        res["earnings_yield"] = cls._safe_div(eps, pit_price).where(has_pos_eps, np.nan)

        # FCF Yield (FCF / Mcap)
        res["fcf_yield"] = cls._safe_div(fcf, mcap)

        # Dividend Yield & Payout Ratio
        div_paid = merged["dividends_paid_financing"].fillna(0).astype(float).abs() if "dividends_paid_financing" in merged.columns else pd.Series(0, index=merged.index)
        res["dividend_yield"] = cls._safe_div(div_paid, mcap).where(mcap.notna() & (mcap > 0), np.nan)
        has_pos_pat = pat.notna() & (pat > 0)
        res["dividend_payout_ratio"] = cls._safe_div(div_paid, pat).where(has_pos_pat, np.nan)

        # PEG Ratio (PE / (PAT Growth * 100))
        pat_growth_pct = res["pat_yoy_growth"] * 100.0
        has_pos_growth = pat_growth_pct.notna() & (pat_growth_pct > 0)
        res["peg_ratio"] = cls._safe_div(res["pe_ratio"], pat_growth_pct).where(has_pos_growth, np.nan)

        res["calculation_version"] = calculation_version
        return cls._clean_and_round(res)

    @staticmethod
    def _safe_growth(current: pd.Series, base: pd.Series, min_base: float = 0.001) -> pd.Series:
        """Calculate percentage growth with strict negative/zero/near-zero denominator protection."""
        valid_mask = (base.notna()) & (current.notna()) & (base.abs() >= min_base)
        growth = (current - base) / base.abs()
        growth = growth.where(growth.abs() < 99999.0, np.nan)
        return growth.where(valid_mask, np.nan)

    @staticmethod
    def _safe_div(num: pd.Series, denom: pd.Series, min_denom: float = 1e-6) -> pd.Series:
        """Safe division preventing ZeroDivision, near-zero explosion, and infinity."""
        valid_mask = (num.notna()) & (denom.notna()) & (denom.abs() >= min_denom)
        res = num / denom
        res = res.where(res.abs() < 999999.0, np.nan)
        return res.where(valid_mask, np.nan)

    @staticmethod
    def _clean_and_round(df: pd.DataFrame) -> pd.DataFrame:
        """Replace infs and round numeric feature columns."""
        df = df.replace([np.inf, -np.inf], np.nan)
        cols_6dec = [
            "revenue_qoq_growth", "revenue_yoy_growth", "revenue_ttm_growth",
            "ebitda_qoq_growth", "ebitda_yoy_growth", "ebitda_ttm_growth",
            "ebit_qoq_growth", "ebit_yoy_growth", "ebit_ttm_growth",
            "pat_qoq_growth", "pat_yoy_growth", "pat_ttm_growth",
            "eps_qoq_growth", "eps_yoy_growth", "eps_ttm_growth",
            "gross_margin", "ebitda_margin", "ebit_margin", "pat_margin",
            "roe", "roce", "roa", "roic",
            "current_ratio", "quick_ratio", "cash_ratio",
            "debt_to_equity", "debt_to_assets", "net_debt_to_ebitda", "interest_coverage", "cash_to_debt",
            "cfo_to_pat", "fcf_to_pat", "cfo_margin", "fcf_margin", "cfo_yoy_growth", "fcf_yoy_growth",
            "asset_turnover",
            "pe_ratio", "pb_ratio", "ps_ratio", "ev_to_ebitda", "ev_to_ebit", "ev_to_sales",
            "earnings_yield", "fcf_yield", "dividend_yield", "dividend_payout_ratio", "peg_ratio"
        ]
        for col in cols_6dec:
            if col in df.columns:
                df[col] = df[col].round(6)

        cols_2dec = ["receivable_days", "inventory_days", "payable_days", "cash_conversion_cycle", "fcf"]
        for col in cols_2dec:
            if col in df.columns:
                df[col] = df[col].round(2)

        return df
