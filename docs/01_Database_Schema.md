# Table Documentation

---------------------------------------------------------------------------------------

# companies

## Purpose

Stores the basic information of every company.

This table is the master reference table for the entire project.
Every other table links to the company using `company_id`.

---------------------------------------------------------------------------------------

## Used By

- Fundamental Data Collection
- Technical Data Collection
- News Agent
- Technical Agent
- Fundamental Agent
- Portfolio Agent

---------------------------------------------------------------------------------------

## Columns

| Column | Type | Description |
|---------|------|-------------|
| company_id | SERIAL | Primary Key |
| symbol | VARCHAR | Internal company symbol (Example: ITC) |
| company_name | VARCHAR | Company Name |
| nse_code | VARCHAR | NSE Trading Code |
| bse_code | VARCHAR | BSE Trading Code |
| sector_id | INTEGER | FK → sectors |
| industry_id | INTEGER | FK → industries |
| macro_sector | VARCHAR | Business Sector |
| sub_industry | VARCHAR | Business Industry |
| market_cap | NUMERIC | Market Capitalization |
| exchange | VARCHAR | NSE/BSE |
| currency | VARCHAR | Trading Currency |
| website | TEXT | Company Website |
| company_description | TEXT | Company Description |
| data_provider_id | INTEGER | FK → data_providers |
| created_at | TIMESTAMP | Record Created |
| updated_at | TIMESTAMP | Record Updated |

---------------------------------------------------------------------------------------

## Relationships

companies
│
├── sectors
├── industries
├── data_providers
└── price_history

---------------------------------------------------------------------------------------

## Notes

Stores only permanent company information.

No historical data is stored here.

=======================================================================================

# sectors

## Purpose

Stores all business sectors.

Example

- FMCG
- Banking
- Information Technology

---------------------------------------------------------------------------------------

## Used By

- companies

---------------------------------------------------------------------------------------

## Relationships

One Sector → Many Companies

---------------------------------------------------------------------------------------

## Notes

Static reference table.

=======================================================================================

# industries

## Purpose

Stores industries inside each sector.

Example

Sector

FMCG

↓

Industry

Cigarettes

---------------------------------------------------------------------------------------

## Used By

- companies

---------------------------------------------------------------------------------------

## Relationships

One Industry → Many Companies

=======================================================================================

# data_providers

## Purpose

Stores every external data source used in DynamiVest.

---------------------------------------------------------------------------------------

## Used By

- companies
- price_history

---------------------------------------------------------------------------------------

## Current Providers

| Provider | Type |
|----------|------|
| FinEdge | API |
| Yahoo Finance | Market Data |

---------------------------------------------------------------------------------------

## Columns

| Column | Description |
|---------|-------------|
| provider_id | Primary Key |
| provider_name | Provider Name |
| provider_type | API Type |
| website | Official Website |
| description | Description |
| created_at | Created Timestamp |
| updated_at | Updated Timestamp |

=======================================================================================

# price_history

## Purpose

Stores raw historical market price data.

This is the foundation table for the Technical Analysis Module.

---------------------------------------------------------------------------------------

## Used By

- Technical Indicators
- Candlestick Patterns
- Market Structure
- Technical Agent
- Portfolio Evaluation

---------------------------------------------------------------------------------------

## Timeframes (V1)

- Daily (1d)
- 4 Hour (4h)

---------------------------------------------------------------------------------------

## Columns

| Column | Description |
|---------|-------------|
| price_id | Primary Key |
| company_id | FK → companies |
| provider_id | FK → data_providers |
| timeframe | Candle Timeframe |
| candle_datetime | Date & Time |
| open_price | Open Price |
| high_price | High Price |
| low_price | Low Price |
| close_price | Close Price |
| adjusted_close | Adjusted Close |
| volume | Trading Volume |
| created_at | Created Timestamp |
| updated_at | Updated Timestamp |

---------------------------------------------------------------------------------------

## Relationships

price_history

↓

companies

↓

data_providers

---------------------------------------------------------------------------------------

## Notes

Stores only raw OHLCV market data.

Does NOT store

- RSI
- MACD
- EMA
- AI Predictions
- Candlestick Patterns

These will be stored in separate tables.

=======================================================================================

# Current Database Architecture

```
                data_providers
                       │
                       │
         ┌─────────────┴─────────────┐
         │                           │
         ▼                           ▼
     companies                price_history
         │
    ┌────┴────┐
    ▼         ▼
 sectors   industries
```

=======================================================================================

# Current Database Status

| Table | Status |
|--------|--------|
| companies | ✅ Completed |
| sectors | ✅ Completed |
| industries | ✅ Completed |
| data_providers | ✅ Completed |
| price_history | ✅ Completed |

=======================================================================================

# Successfully Implemented

## Reference Data

- Companies
- Sectors
- Industries
- Data Providers

---------------------------------------------------------------------------------------

## Technical Data

- Yahoo Finance Integration
- Historical Daily Data
- Historical 4 Hour Data
- Price History Table

---------------------------------------------------------------------------------------

## ETL

- Yahoo Client
- Technical API
- Technical Pipeline
- Technical Loader

---------------------------------------------------------------------------------------

## Verified

- Database Connection
- Foreign Keys
- Company Lookup
- Provider Lookup
- Duplicate Protection
- End-to-End Technical Pipeline
- Successfully Loaded ITC Historical Data

=======================================================================================

# Next Database Tables

The following tables will be created next.

- technical_indicators
- candlestick_patterns
- market_structure
- support_resistance
- trend_analysis

These tables will use `company_id` and reference data from `price_history`.