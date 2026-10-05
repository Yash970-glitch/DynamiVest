"""
Generic ETL Transformer
"""


class Transformer:
    @staticmethod
    def _to_date(value):
        """
        Convert FinEdge date values such as 20260331
        into a PostgreSQL-compatible date string.
        """

        if value is None:
            return None

        value = str(value)

        if len(value) == 8 and value.isdigit():
            year = int(value[:4])
            if 1900 <= year <= 2099:
                return (
                    f"{value[:4]}-"
                    f"{value[4:6]}-"
                    f"{value[6:8]}"
                )
            return None

        return value

    @staticmethod
    def transform_price_history(data):

        if not isinstance(data, dict):
            raise TypeError(
                "FinEdge price response must be a dictionary."
            )

        prices = data.get("price")

        if not isinstance(prices, list):
            raise ValueError(
                "FinEdge price response does not contain a valid 'price' list."
            )

        records = []

        for item in prices:

            if not isinstance(item, dict):
                continue

            quote_date = Transformer._to_date(item.get("quote_date") or item.get("date") or item.get("quoteDate"))
            open_price = item.get("open_price") or item.get("openPrice") or item.get("open")
            high_price = item.get("high_price") or item.get("highPrice") or item.get("high")
            low_price = item.get("low_price") or item.get("lowPrice") or item.get("low")
            close_price = item.get("close_price") or item.get("closePrice") or item.get("close")
            volume = item.get("volume")

            # ---------------------------------------------
            # Required market fields
            # ---------------------------------------------

            if quote_date is None:
                continue

            if (
                open_price is None
                or high_price is None
                or low_price is None
                or close_price is None
            ):
                continue

            # ---------------------------------------------
            # Reject invalid zero-price records
            # ---------------------------------------------

            if (
                float(open_price) <= 0
                or float(high_price) <= 0
                or float(low_price) <= 0
                or float(close_price) <= 0
            ):
                continue

            # ---------------------------------------------
            # OHLC validation
            # ---------------------------------------------

            open_price = float(open_price)
            high_price = float(high_price)
            low_price = float(low_price)
            close_price = float(close_price)

            if high_price < low_price:
                continue

            if not (
                low_price <= open_price <= high_price
                and low_price <= close_price <= high_price
            ):
                continue

            # ---------------------------------------------
            # Normalize record
            # ---------------------------------------------

            records.append(
                {
                    "candle_datetime": quote_date,
                    "open_price": open_price,
                    "high_price": high_price,
                    "low_price": low_price,
                    "close_price": close_price,
                    "adjusted_close": close_price,
                    "volume": (
                        int(volume)
                        if volume is not None
                        else None
                    ),
                }
            )

        records.sort(
            key=lambda record: record["candle_datetime"]
        )

        return records    
    def transform_company(self, data):

        return {
            "symbol": data.get("symbol"),
            "company_name": data.get("name"),

            "nse_code": data.get("nse_code"),
            "bse_code": data.get("bse_code"),

            "sector": data.get("sector"),
            "industry": data.get("industry"),

            "macro_sector": data.get("macro_sector"),
            "sub_industry": data.get("sub_industry"),

            "exchange": "NSE",
            "currency": "INR",

            "website": data.get("website"),
            "company_description": data.get("description"),
        }

    @staticmethod
    def _derive_period_metadata(period_start_str: str | None, period_end_str: str | None, period_type: str = "annual") -> dict:
        """
        Derives period_type ('annual' vs 'quarterly'), fiscal_year, fiscal_quarter ('Q1'..'Q4', 'FY'),
        and period_label ('FY 2025-26 Q1', 'FY 2025-26 Annual')
        according to the Indian corporate fiscal year calendar (Apr 1 - Mar 31).
        """
        from datetime import datetime

        if not period_end_str:
            return {
                "period_type": period_type,
                "fiscal_year": None,
                "fiscal_quarter": "FY" if period_type == "annual" else None,
                "period_label": None,
            }

        try:
            end_dt = datetime.strptime(str(period_end_str)[:10], "%Y-%m-%d")
        except Exception:
            return {
                "period_type": period_type,
                "fiscal_year": None,
                "fiscal_quarter": "FY" if period_type == "annual" else None,
                "period_label": None,
            }

        end_year = end_dt.year
        end_month = end_dt.month

        # Duration in days
        duration_days = 365
        if period_start_str:
            try:
                start_dt = datetime.strptime(str(period_start_str)[:10], "%Y-%m-%d")
                duration_days = (end_dt - start_dt).days
            except Exception:
                pass

        if period_type == "annual" or duration_days > 180:
            p_type = "annual"
            fiscal_quarter = "FY"
            fiscal_year = end_year if end_month <= 3 else end_year + 1
            prev_yr = fiscal_year - 1
            period_label = f"FY {prev_yr}-{str(fiscal_year)[-2:]} Annual"
        else:
            p_type = "quarterly"
            if end_month in (4, 5, 6):
                fiscal_quarter = "Q1"
                fiscal_year = end_year + 1
            elif end_month in (7, 8, 9):
                fiscal_quarter = "Q2"
                fiscal_year = end_year + 1
            elif end_month in (10, 11, 12):
                fiscal_quarter = "Q3"
                fiscal_year = end_year + 1
            else:  # 1, 2, 3
                fiscal_quarter = "Q4"
                fiscal_year = end_year

            prev_yr = fiscal_year - 1
            period_label = f"FY {prev_yr}-{str(fiscal_year)[-2:]} {fiscal_quarter}"

        return {
            "period_type": p_type,
            "fiscal_year": fiscal_year,
            "fiscal_quarter": fiscal_quarter,
            "period_label": period_label,
        }

    def transform_income_statement(self, data, period_type: str = "annual"):
        p_start = self._to_date(data.get("period_start"))
        p_end = self._to_date(data.get("period_end"))
        meta = self._derive_period_metadata(p_start, p_end, period_type=period_type)

        return {
            "period_start": p_start,
            "period_end": p_end,
            "result_date": self._to_date(data.get("result_date")),

            "period_type": meta["period_type"],
            "fiscal_year": meta["fiscal_year"],
            "fiscal_quarter": meta["fiscal_quarter"],
            "period_label": meta["period_label"],

            "revenue_from_operations": data.get("revenueFromOperations") or data.get("revenue_from_operations"),
            "other_revenue_from_operations": data.get("otherRevenueFromOperations") or data.get("other_revenue_from_operations"),
            "other_income": data.get("otherIncome") or data.get("other_income"),
            "total_income": data.get("income") or data.get("total_income"),
            "total_expenses": data.get("expenses") or data.get("total_expenses"),

            "cost_of_materials_consumed": data.get("costOfMaterialsConsumed") or data.get("cost_of_materials_consumed"),
            "purchases_of_stock_in_trade": data.get("purchasesOfStockInTrade") or data.get("purchases_of_stock_in_trade"),
            "changes_in_inventories": data.get("changesInInventories") or data.get("changes_in_inventories"),
            "employee_benefit_expense": data.get("employeeBenefitExpense") or data.get("employee_benefit_expense"),
            "depreciation_and_amortisation": data.get("depreciationAndAmortisation") or data.get("depreciation_and_amortisation"),
            "finance_costs": data.get("financeCosts") or data.get("finance_costs"),
            "other_expenses": data.get("otherExpenses") or data.get("other_expenses"),

            "profit_before_tax": data.get("profitBeforeTax") or data.get("profit_before_tax"),
            "current_tax": data.get("currentTax") or data.get("current_tax"),
            "deferred_tax": data.get("deferredTax") or data.get("deferred_tax"),
            "tax_expense": data.get("taxExpense") or data.get("tax_expense"),

            "exceptional_items_before_tax": data.get("exceptionalItemsBeforeTax") or data.get("exceptional_items_before_tax"),
            "extraordinary_items": data.get("extraordinaryItems") or data.get("extraordinary_items"),

            "diluted_outstanding_shares": data.get("dilutedOutstandingShares") or data.get("diluted_outstanding_shares"),
            "eps": data.get("eps"),

            "other_comprehensive_income_net_of_taxes": data.get("otherComprehensiveIncomeNetOfTaxes") or data.get("other_comprehensive_income_net_of_taxes"),
            "non_controlling_interests": data.get("nonControllingInterests") or data.get("non_controlling_interests"),
        }

    def transform_balance_sheet(self, data, period_type: str = "annual"):
        p_start = self._to_date(data.get("period_start"))
        p_end = self._to_date(data.get("period_end"))
        meta = self._derive_period_metadata(p_start, p_end, period_type=period_type)

        return {
            "period_start": p_start,
            "period_end": p_end,
            "result_date": self._to_date(data.get("result_date")),

            "period_type": meta["period_type"],
            "fiscal_year": meta["fiscal_year"],
            "fiscal_quarter": meta["fiscal_quarter"],
            "period_label": meta["period_label"],

            "total_assets": data.get("assets") or data.get("total_assets"),
            "current_assets": data.get("currentAssets") or data.get("current_assets"),
            "noncurrent_assets": data.get("noncurrentAssets") or data.get("noncurrent_assets"),

            "cash_and_cash_equivalents": data.get("cashAndCashEquivalents") or data.get("cash_and_cash_equivalents"),
            "other_bank_balances": data.get("otherBankBalances") or data.get("other_bank_balances"),

            "current_investments": data.get("currentInvestments") or data.get("current_investments"),
            "noncurrent_investments": data.get("noncurrentInvestments") or data.get("noncurrent_investments"),

            "current_financial_assets": data.get("currentFinancialAssets") or data.get("current_financial_assets"),
            "noncurrent_financial_assets": data.get("noncurrentFinancialAssets") or data.get("noncurrent_financial_assets"),

            "trade_receivables_current": data.get("tradeReceivablesCurrent") or data.get("trade_receivables_current"),
            "trade_receivables_noncurrent": data.get("tradeReceivablesNoncurrent") or data.get("trade_receivables_noncurrent"),

            "inventories": data.get("inventories"),
            "property_plant_equipment": data.get("propertyPlantAndEquipment") or data.get("property_plant_equipment"),
            "capital_work_in_progress": data.get("capitalWorkInProgress") or data.get("capital_work_in_progress"),
            "intangible_assets": data.get("otherIntangibleAssets") or data.get("intangible_assets"),

            "total_liabilities": data.get("liabilities") or data.get("total_liabilities"),
            "current_liabilities": data.get("currentLiabilities") or data.get("current_liabilities"),
            "noncurrent_liabilities": data.get("noncurrentLiabilities") or data.get("noncurrent_liabilities"),

            "trade_payables_current": data.get("tradePayablesCurrent") or data.get("trade_payables_current"),
            "trade_payables_noncurrent": data.get("tradePayablesNoncurrent") or data.get("trade_payables_noncurrent"),

            "current_financial_liabilities": data.get("currentFinancialLiabilities") or data.get("current_financial_liabilities"),
            "noncurrent_financial_liabilities": data.get("noncurrentFinancialLiabilities") or data.get("noncurrent_financial_liabilities"),

            "borrowings_current": data.get("borrowingsCurrent") or data.get("borrowings_current"),
            "borrowings_noncurrent": data.get("borrowingsNoncurrent") or data.get("borrowings_noncurrent"),

            "current_tax_liabilities": data.get("currentTaxLiabilities") or data.get("current_tax_liabilities"),
            "provisions_current": data.get("provisionsCurrent") or data.get("provisions_current"),
            "provisions_noncurrent": data.get("provisionsNoncurrent") or data.get("provisions_noncurrent"),

            "other_current_liabilities": data.get("otherCurrentLiabilities") or data.get("other_current_liabilities"),
            "other_noncurrent_liabilities": data.get("otherNoncurrentLiabilities") or data.get("other_noncurrent_liabilities"),

            "total_equity": data.get("totalEquity") or data.get("total_equity"),
            "equity_capital": data.get("equityCapital") or data.get("equity_capital"),
            "reserves": data.get("reserves"),

            "deferred_tax_assets_net": data.get("deferredTaxAssetsNet") or data.get("deferred_tax_assets_net"),
            "deferred_tax_liabilities_net": data.get("deferredTaxLiabilitiesNet") or data.get("deferred_tax_liabilities_net"),
        }

    def transform_cash_flow(self, data, period_type: str = "annual"):
        p_start = self._to_date(data.get("period_start"))
        p_end = self._to_date(data.get("period_end"))
        meta = self._derive_period_metadata(p_start, p_end, period_type=period_type)

        return {
            "period_start": p_start,
            "period_end": p_end,
            "result_date": self._to_date(data.get("result_date")),

            "period_type": meta["period_type"],
            "fiscal_year": meta["fiscal_year"],
            "fiscal_quarter": meta["fiscal_quarter"],
            "period_label": meta["period_label"],

            "cash_flows_from_operating_activities": data.get("cashFlowsFromOperatingActivities") or data.get("cash_flows_from_operating_activities"),
            "adjustments_for_working_capital_change": data.get("adjustmentsForWorkingCapitalChange") or data.get("adjustments_for_working_capital_change"),
            "income_taxes_paid_operating": data.get("incomeTaxesPaidOrRefundClassifiedAsOperating") or data.get("income_taxes_paid_operating"),
            "interest_paid_operating": data.get("interestPaidClassifiedAsOperating") or data.get("interest_paid_operating"),
            "interest_received_operating": data.get("interestReceivedClassifiedAsOperating") or data.get("interest_received_operating"),

            "cash_flows_from_investing_activities": data.get("cashFlowsFromInvestingActivities") or data.get("cash_flows_from_investing_activities"),
            "purchase_of_ppe": data.get("purchaseOfPPEClassifiedAsInvesting") or data.get("purchase_of_ppe"),
            "purchase_of_intangible_assets": data.get("purchaseOfIntangibleAssetsClassifiedAsInvesting") or data.get("purchase_of_intangible_assets"),
            "purchase_of_fixed_intangible_assets": data.get("purchaseOfFixed&IntangibleAssets") or data.get("purchase_of_fixed_intangible_assets"),
            "sale_of_fixed_intangible_assets": data.get("saleOfFixed&IntangibleAssets") or data.get("sale_of_fixed_intangible_assets"),
            "dividends_received_investing": data.get("dividendsReceivedClassifiedAsInvesting") or data.get("dividends_received_investing"),
            "interest_received_investing": data.get("interestReceivedClassifiedAsInvesting") or data.get("interest_received_investing"),
            "obtaining_control_of_subsidiaries": data.get("obtainingControlOfSubsidiariesClassifiedAsInvesting") or data.get("obtaining_control_of_subsidiaries"),
            "losing_control_of_subsidiaries": data.get("losingControlOfSubsidiariesClassifiedAsInvesting") or data.get("losing_control_of_subsidiaries"),
            "other_investing_cash_flows": data.get("otherInflowsOutflowsOfCashClassifiedAsInvesting") or data.get("other_investing_cash_flows"),

            "cash_flows_from_financing_activities": data.get("cashFlowsFromFinancingActivities") or data.get("cash_flows_from_financing_activities"),
            "dividends_paid_financing": data.get("dividendsPaidClassifiedAsFinancing") or data.get("dividends_paid_financing"),
            "repayments_of_borrowings": data.get("repaymentsOfBorrowingsClassifiedAsFinancing") or data.get("repayments_of_borrowings"),
            "proceeds_from_borrowings": data.get("proceedsFromBorrowingsClassifiedAsFinancing") or data.get("proceeds_from_borrowings"),

            "foreign_exchange_effects": data.get("foreignExchangeEffects ") or data.get("foreignExchangeEffects") or data.get("foreign_exchange_effects"),
            "net_cash_flow": data.get("netCashFlow") or data.get("net_cash_flow"),
        }

    @staticmethod
    def transform_yahoo_index_price(data) -> list[dict]:
        """
        Transform raw Yahoo Finance chart API payload (DataFrame or dict) into
        normalized index_price_history candle records.
        """
        import pandas as pd
        records = []

        if isinstance(data, pd.DataFrame):
            if data.empty:
                return []

            for idx, row in data.iterrows():
                date_part = idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)[:10]
                dt_str = f"{date_part}T00:00:00+00:00"

                open_p = row.get("Open")
                high_p = row.get("High")
                low_p = row.get("Low")
                close_p = row.get("Close")
                vol = row.get("Volume")

                if pd.isna(open_p) or pd.isna(high_p) or pd.isna(low_p) or pd.isna(close_p):
                    continue

                open_p = float(open_p)
                high_p = max(float(high_p), float(open_p), float(close_p))
                low_p = min(float(low_p), float(open_p), float(close_p))
                close_p = float(close_p)

                if open_p <= 0 or high_p <= 0 or low_p <= 0 or close_p <= 0:
                    continue

                points_change = round(close_p - open_p, 4)
                change_pct = round((close_p - open_p) / open_p * 100, 6)

                records.append({
                    "candle_datetime": dt_str,
                    "open_price": round(open_p, 4),
                    "high_price": round(high_p, 4),
                    "low_price": round(low_p, 4),
                    "close_price": round(close_p, 4),
                    "volume": int(vol) if (vol is not None and not pd.isna(vol)) else None,
                    "points_change": points_change,
                    "change_pct": change_pct,
                })

            records.sort(key=lambda r: r["candle_datetime"])
            return records

        if not isinstance(data, dict):
            return []

        chart = data.get("chart", {})
        results = chart.get("result", [])

        if not results or not isinstance(results, list):
            return []

        result = results[0]
        timestamps = result.get("timestamp", [])
        indicators = result.get("indicators", {})
        quotes_list = indicators.get("quote", [])

        if not timestamps or not quotes_list:
            return []

        quote = quotes_list[0]
        open_list = quote.get("open", [])
        high_list = quote.get("high", [])
        low_list = quote.get("low", [])
        close_list = quote.get("close", [])
        volume_list = quote.get("volume", [])

        from datetime import datetime, timezone

        for i, ts in enumerate(timestamps):
            if ts is None:
                continue

            open_p = open_list[i] if i < len(open_list) else None
            high_p = high_list[i] if i < len(high_list) else None
            low_p = low_list[i] if i < len(low_list) else None
            close_p = close_list[i] if i < len(close_list) else None
            vol = volume_list[i] if i < len(volume_list) else None

            if open_p is None or high_p is None or low_p is None or close_p is None:
                continue

            open_p = float(open_p)
            high_p = max(float(high_p), float(open_p), float(close_p))
            low_p = min(float(low_p), float(open_p), float(close_p))
            close_p = float(close_p)

            if open_p <= 0 or high_p <= 0 or low_p <= 0 or close_p <= 0:
                continue

            date_part = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
            dt_str = f"{date_part}T00:00:00+00:00"

            points_change = round(close_p - open_p, 4)
            change_pct = round((close_p - open_p) / open_p * 100, 6)

            records.append({
                "candle_datetime": dt_str,
                "open_price": round(open_p, 4),
                "high_price": round(high_p, 4),
                "low_price": round(low_p, 4),
                "close_price": round(close_p, 4),
                "volume": int(vol) if vol is not None else None,
                "points_change": points_change,
                "change_pct": change_pct,
            })

        records.sort(key=lambda r: r["candle_datetime"])
        return records

        