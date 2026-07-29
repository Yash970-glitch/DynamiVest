from backend.config.settings import FINEDGE_API_KEY
from backend.providers.finedge.client import FinEdgeClient
from backend.providers.finedge.company import CompanyAPI


client = FinEdgeClient(FINEDGE_API_KEY)

company = CompanyAPI(client)

print(company.get_company_profile("ITC"))