# DynamiVest Database Schema
**Version:** 1.0
**Database:** PostgreSQL
**Status:** In Design

---------------------------------------------------------------------------------------
# 1. Purpose

The PostgreSQL database is the Single Source of Truth for DynamiVest.

It stores:

- Reference data
- Raw market and company data
- Calculated features and analytics
- AI agent outputs
- Portfolio data
- System metadata

No AI agent will directly access external APIs.
All agents will read from and write to this database.

---------------------------------------------------------------------------------------

# 2. Design Principles

## 2.1 Single Source of Truth

Every component reads from the same PostgreSQL database.

---------------------------------------------------------------------------------------

## 2.2 Separation of Responsibilities

The database is divided into independent logical sections.

---------------------------------------------------------------------------------------

## 2.3 Reusable Features

Financial ratios, technical indicators and risk metrics are calculated once and reused.

---------------------------------------------------------------------------------------

## 2.4 Explainable AI

Every AI-generated result is stored with timestamps, version information and confidence scores.

----------------------------------------------------------------------------------------

## 2.5 Extensible Design

The schema should support:

- New data providers
- New AI agents
- New portfolio models
- Additional financial markets

without requiring major redesign.

# Table Documentation
 
## companies
### Purpose

Stores permanent company reference information.

### Used By

- Data Collection Layer
- Fundamental Agent
- Technical Agent
- Portfolio Agent
- News Agent

### Columns

| Column | Type | Description |
|---------|------|-------------|
| company_id | BIGSERIAL | Primary Key |
| symbol | VARCHAR(20) | Trading Symbol |
| isin | VARCHAR(20) | ISIN |
| company_name | VARCHAR(255) | Official Name |
| short_name | VARCHAR(100) | Display Name |
| sector_id | BIGINT | FK → sectors |
| industry_id | BIGINT | FK → industries |
| exchange | VARCHAR(10) | NSE/BSE |
| listing_date | DATE | Listing Date |
| face_value | NUMERIC(10,2) | Face Value |
| currency | VARCHAR(10) | Currency |
| website | VARCHAR(255) | Official Website |
| company_description | TEXT | Business Description |
| data_provider_id | BIGINT | FK → data_providers |
| created_at | TIMESTAMP | Created Timestamp |
| updated_at | TIMESTAMP | Updated Timestamp |

### Relationships

- sectors
- industries
- data_providers

### Notes

Stores only static company reference data.

## sectors
### Purpose

Stores the list of business sectors used by DynamiVest.

### Used By

- Companies Table
- Fundamental Agent
- Portfolio Agent
- Sector Rotation Agent
- Screening Engine

### Columns

| Column | Type | Description |
|---------|------|-------------|
| sector_id | BIGSERIAL | Primary Key |
| sector_name | VARCHAR(100) | Sector Name |
| sector_code | VARCHAR(30) | Sector Code |
| description | TEXT | Description |
| data_provider_id | BIGINT | FK → data_providers |
| created_at | TIMESTAMP | Created Timestamp |
| updated_at | TIMESTAMP | Updated Timestamp |

### Relationships

One sector → Many companies

### Notes

Stores only static sector reference information.
---------------------------------------------------------------------------------------

# 3. Logical Database Architecture

The database is divided into five logical sections.

## Section 1 — Reference Data

Stores relatively static information.

Examples:

- Companies
- Sectors
- Industries
- Exchanges
- Peer Mapping

---------------------------------------------------------------------------------------

## Section 2 — Raw Market Data

Stores raw information received from APIs.

Examples:

- Financial Statements
- Historical Prices
- News
- Shareholding
- Corporate Actions

---------------------------------------------------------------------------------------

## Section 3 — Feature & Analytics Store

Stores reusable calculated features.

Examples:

- Financial Ratios
- Technical Indicators
- Growth Metrics
- Risk Metrics

---------------------------------------------------------------------------------------

## Section 4 — Agent Output Store

Stores AI-generated analyses.

Examples:

- Fundamental Analysis
- Technical Analysis
- News Analysis
- Sector Analysis
- Risk Analysis
- Reasoning

---------------------------------------------------------------------------------------

## Section 5 — Portfolio Store

Stores investor-facing portfolio information.

Examples:

- Portfolio
- Portfolio Holdings
- Portfolio Evaluation
- Rebalancing Recommendations

----------------------------------------------------------------------------------------

# 4. Database Naming Conventions

Table Names

- lowercase
- snake_case
- plural

Example:

companies
financial_statements
technical_indicators

---------------------------------------------------------------------------------------

Column Names

- lowercase
- snake_case

Example:

company_id
company_name
created_at

---------------------------------------------------------------------------------------

Primary Keys

Use:

id

Example:

company_id
portfolio_id
analysis_id

---------------------------------------------------------------------------------------

Foreign Keys

Always reference the primary key.

Example:

company_id
portfolio_id

---------------------------------------------------------------------------------------

Timestamps

Every major table should contain

created_at

updated_at

---------------------------------------------------------------------------------------

# Database Development Status

| Table | Status |
|--------|--------|
| companies | Completed |
| sectors |  Pending |
| industries |  Pending |
| peer_mapping |  Pending |
| data_providers |  Pending |


# Rule 6: Every Table Must Answer Five Questions

Before we freeze any future table, we will answer:

Why does this table exist?
Who writes to this table?
Who reads from this table?
What should never be stored here?
How often does the data change?