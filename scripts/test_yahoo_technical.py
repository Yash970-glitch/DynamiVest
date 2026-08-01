import yfinance as yf

symbol = "ITC.NS"

# Daily Data
daily = yf.download(
    symbol,
    period="1mo",
    interval="1d",
    auto_adjust=False,
    progress=False
)

print("\n===== DAILY =====")
print(daily.head())
print("\nColumns:", list(daily.columns))

# 4 Hour Data
four_hour = yf.download(
    symbol,
    period="60d",
    interval="90m",   # We'll discuss 4h below
    auto_adjust=False,
    progress=False
)

print("\n===== INTRADAY =====")
print(four_hour.head())
print("\nColumns:", list(four_hour.columns))
print(daily.dtypes)
print(four_hour.dtypes)