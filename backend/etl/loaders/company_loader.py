"""
Company Loader

Purpose:
    Handles all database operations related to companies.
"""

from backend.etl.loaders.base_loader import BaseLoader


class CompanyLoader(BaseLoader):

    def save_company(self, company):

        provider_id = self.get_provider_id("FinEdge")

        sector_id = self.get_or_create(
            table="sectors",
            id_column="sector_id",
            key_column="sector_name",
            value=company["sector"],
        )

        industry_id = self.get_or_create(
            table="industries",
            id_column="industry_id",
            key_column="industry_name",
            value=company["industry"],
            extra_columns=["sector_id"],
            extra_values=[sector_id],
        )

        self.insert(
            """
            INSERT INTO companies
            (
                symbol,
                company_name,
                nse_code,
                bse_code,
                sector_id,
                industry_id,
                macro_sector,
                sub_industry,
                market_cap,
                exchange,
                currency,
                website,
                company_description,
                data_provider_id
            )
            VALUES
            (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT(symbol)
            DO UPDATE SET
                company_name = EXCLUDED.company_name,
                nse_code = EXCLUDED.nse_code,
                bse_code = EXCLUDED.bse_code,
                sector_id = EXCLUDED.sector_id,
                industry_id = EXCLUDED.industry_id,
                macro_sector = EXCLUDED.macro_sector,
                sub_industry = EXCLUDED.sub_industry,
                market_cap = EXCLUDED.market_cap,
                exchange = EXCLUDED.exchange,
                currency = EXCLUDED.currency,
                website = EXCLUDED.website,
                company_description = EXCLUDED.company_description,
                data_provider_id = EXCLUDED.data_provider_id;
            """,
            (
                company["symbol"],
                company["company_name"],
                company["nse_code"],
                company["bse_code"],
                sector_id,
                industry_id,
                company["macro_sector"],
                company["sub_industry"],
                company["market_cap"],
                company["exchange"],
                company["currency"],
                company["website"],
                company["company_description"],
                provider_id,
            ),
        )