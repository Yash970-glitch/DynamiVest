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

Soft Delete

Not included in Version 1.0.