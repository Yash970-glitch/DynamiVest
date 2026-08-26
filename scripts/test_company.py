from backend.config.settings import FINEDGE_API_KEY
from backend.providers.finedge.client import FinEdgeClient
from backend.providers.finedge.company import CompanyAPI

from backend.etl.pipelines.company_pipeline import CompanyPipeline


def main():

    client = FinEdgeClient(FINEDGE_API_KEY)

    company_api = CompanyAPI(client)

    pipeline = CompanyPipeline(company_api)

    data = pipeline.run("TCS")

    print(data)
    profile = company_api.get_company_profile("TCS")
    print(profile)

if __name__ == "__main__":
    main()
