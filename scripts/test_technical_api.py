from backend.providers.yahoo.client import YahooClient
from backend.providers.yahoo.technical import TechnicalAPI


client = YahooClient()
technical_api = TechnicalAPI(client)

daily = technical_api.get_daily_history("ITC.NS")
hourly = technical_api.get_4h_history("ITC.NS")

print("Daily:", daily.shape)
print("Hourly:", hourly.shape)