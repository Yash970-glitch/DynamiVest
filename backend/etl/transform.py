"""
Generic ETL Transformer
"""


class Transformer:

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

            "market_cap": data.get("market_cap"),

            "exchange": "NSE",
            "currency": "INR",

            "website": data.get("website"),
            "company_description": data.get("description"),
        }