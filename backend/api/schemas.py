"""
Pydantic API Request and Response Models for DynamiVest
"""

from datetime import date
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field


class CompanyAnalysisRequest(BaseModel):
    symbol: str = Field(..., description="Stock ticker symbol (e.g. 'TCS', 'RELIANCE', 'ITC')")
    as_of_date: Optional[date] = Field(None, description="Point-in-time evaluation date")
    force_refresh: bool = Field(False, description="Bypass evidence cache and recalculate all agents")


class PortfolioConstructRequest(BaseModel):
    candidate_symbols: List[str] = Field(..., min_length=2, description="List of candidate stock tickers")
    total_capital: float = Field(..., gt=0, description="Total client investment capital in INR")
    objective: str = Field("MAX_SHARPE", description="'MAX_SHARPE', 'MIN_VOLATILITY', or 'BALANCED'")
    min_weight: float = Field(0.05, ge=0.0, le=1.0, description="Minimum weight per asset")
    max_weight: float = Field(0.40, ge=0.0, le=1.0, description="Maximum weight per asset")
    max_sector_weight: float = Field(0.50, ge=0.0, le=1.0, description="Maximum weight per sector")
    cash_buffer_weight: float = Field(0.05, ge=0.0, le=1.0, description="Mandatory cash buffer weight")
    as_of_date: Optional[date] = Field(None, description="Point-in-time calculation date")


class PortfolioEvaluateRequest(BaseModel):
    holdings: Dict[str, float] = Field(..., description="Mapping of ticker symbols to portfolio weights or values")
    total_capital: Optional[float] = Field(None, gt=0, description="Optional total capital in INR")
    as_of_date: Optional[date] = Field(None, description="Point-in-time evaluation date")
    benchmark_symbol: str = Field("NIFTY 50", description="Benchmark index symbol for comparison")


class PortfolioRebalanceRequest(BaseModel):
    holdings: Dict[str, float] = Field(..., description="Current portfolio holdings and weights")
    total_portfolio_value: float = Field(..., gt=0, description="Exact total portfolio value in INR")
    candidate_universe: Optional[List[str]] = Field(None, description="Optional replacement candidate tickers")
    min_weight: float = Field(0.05, ge=0.0, le=1.0)
    max_weight: float = Field(0.40, ge=0.0, le=1.0)
    max_sector_weight: float = Field(0.50, ge=0.0, le=1.0)
    cash_buffer_weight: float = Field(0.05, ge=0.0, le=1.0)
    as_of_date: Optional[date] = Field(None, description="Point-in-time rebalance date")


class APIResponseEnvelope(BaseModel):
    success: bool
    status: str
    message: str
    run_id: Optional[str] = None
    as_of_date: Optional[str] = None
    duration_seconds: float = 0.0
    execution_lineage: List[Dict[str, Any]] = []
    data: Optional[Dict[str, Any]] = None
    warnings: List[str] = []
    errors: List[str] = []
