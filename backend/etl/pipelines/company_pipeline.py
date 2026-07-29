"""
Company ETL Pipeline
"""

from backend.database.connection import get_connection
from backend.etl.extract import Extractor
from backend.etl.validate import Validator
from backend.etl.transform import Transformer
from backend.etl.loaders.company_loader import CompanyLoader


class CompanyPipeline:

    def __init__(self, company_api):
        self.company_api = company_api

    def run(self, symbol):

        connection = get_connection()
        loader = CompanyLoader(connection)

        try:

            # Extract
            extractor = Extractor(self.company_api.get_company_profile)
            raw_data = extractor.extract(symbol)

            # Validate
            validator = Validator()
            validator.validate(raw_data)

            # Transform
            transformer = Transformer()
            company = transformer.transform_company(raw_data)

            # Load
            loader.save_company(company)

            # Commit
            loader.commit()

            print("✅ Company loaded successfully.")

            return company

        except Exception:
            loader.rollback()
            raise

        finally:
            loader.close()
            connection.close()