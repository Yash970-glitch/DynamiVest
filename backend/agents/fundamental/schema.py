"""
Fundamental Analysis Agent - Data Schema & Structured Output Models

Defines strict typed dataclasses for:
- Company & Sector Classification (Financial vs Corporate)
- Multi-Year Financial Statement Trajectories
- 3-Way & 5-Way DuPont Return Decomposition
- Forensic Accounting Checks (Piotroski F-Score, Sloan Accruals, Working Capital Divergence)
- Real-Time Industry Peer Benchmarking & Percentile Rankings
- 5-Pillar Fundamental Scorecard (Growth, Profitability, Solvency, Cash Quality, Valuation)
- Executive Research Synthesis & Risk Assessment
"""

from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from typing import Any, Dict, List, Optional


@dataclass
class CompanyMetadata:
    symbol: str
    company_name: str
    company_id: int
    sector_name: str
    industry_name: str
    is_financial_institution: bool
    latest_fiscal_year: Optional[int] = None
    latest_quarter: Optional[str] = None
    last_close_price: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DuPontAnalysis:
    """3-Way / 5-Way DuPont Analysis for Return on Equity (ROE)."""
    net_profit_margin: Optional[float] = None
    asset_turnover: Optional[float] = None
    financial_leverage: Optional[float] = None  # Assets / Equity
    tax_burden: Optional[float] = None  # Net Income / PBT
    interest_burden: Optional[float] = None  # PBT / EBIT
    operating_margin: Optional[float] = None  # EBIT / Revenue
    calculated_roe: Optional[float] = None
    primary_roe_driver: str = "Balanced"  # Margin Driven, Asset Turnover Driven, Leverage Driven

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PiotroskiFScore:
    """9-Point Piotroski Fundamental Health Score."""
    total_score: int  # 0 to 9
    # Profitability (4 points)
    positive_roa: bool
    positive_cfo: bool
    roa_increasing: bool
    cfo_greater_than_pat: bool
    # Leverage, Liquidity & Source of Funds (3 points)
    lower_leverage: bool
    higher_current_ratio: bool
    no_share_dilution: bool
    # Operating Efficiency (2 points)
    higher_gross_margin: bool
    higher_asset_turnover: bool
    health_classification: str  # Strong (8-9), Moderate (5-7), Weak (0-4)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ForensicAccountingChecks:
    """Quantitative Forensic Accounting & Quality of Earnings Checks."""
    piotroski: PiotroskiFScore
    sloan_accrual_ratio: Optional[float] = None  # (PAT - CFO) / Total Assets
    accrual_quality: str = "Normal"  # High Quality (Cash-Backed), Normal, Warning (Accrual-Heavy)
    revenue_cfo_divergence_warning: bool = False
    receivables_growth_vs_revenue_warning: bool = False
    inventory_buildup_warning: bool = False
    excessive_other_income_reliance: bool = False
    other_income_to_pbt_pct: Optional[float] = None
    red_flags: List[str] = field(default_factory=list)
    positive_quality_signals: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["piotroski"] = self.piotroski.to_dict()
        return d


@dataclass
class PeerMetricComparison:
    metric_key: str
    metric_label: str
    company_value: Optional[float]
    peer_median: Optional[float]
    peer_mean: Optional[float]
    peer_min: Optional[float]
    peer_max: Optional[float]
    percentile_rank: Optional[float]  # 0.0 to 100.0
    relative_position: str  # Top Decile, Above Average, Median, Below Average, Bottom Decile

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PeerBenchmarkAnalysis:
    peer_group_name: str  # Industry name
    peer_count: int
    peers_list: List[str] = field(default_factory=list)
    metric_comparisons: List[PeerMetricComparison] = field(default_factory=list)
    competitive_advantage_summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["metric_comparisons"] = [m.to_dict() for m in self.metric_comparisons]
        return d


@dataclass
class FundamentalPillarsScorecard:
    """5-Pillar Standardized Fundamental Health Scorecard (0 to 100)."""
    growth_score: float  # 0-100
    profitability_score: float  # 0-100
    solvency_score: float  # 0-100
    cash_flow_quality_score: float  # 0-100
    valuation_attractiveness_score: float  # 0-100
    overall_fundamental_score: float  # 0-100 Weighted Average
    health_grade: str  # A+, A, B+, B, C, D
    grade_narrative: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ExecutiveFundamentalSynthesis:
    """Structured synthesis for downstream Reasoning Agent."""
    headline_verdict: str
    overall_fundamental_bias: str  # High Quality Compounder, Sound Business, Average / Fair, Stressed / High Risk, Distressed
    key_strengths: List[str] = field(default_factory=list)
    key_weaknesses: List[str] = field(default_factory=list)
    critical_risks: List[str] = field(default_factory=list)
    earnings_sustainability_assessment: str = ""
    catalysts_to_watch: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class FundamentalAnalysisReport:
    """
    Unified Master Fundamental Analysis Report.
    Strictly non-decision: provides institutional forensic evidence, financial scorecards,
    and peer benchmarks for the Reasoning Agent and Portfolio Optimizer.
    """
    metadata: CompanyMetadata
    dupont_analysis: DuPontAnalysis
    forensics: ForensicAccountingChecks
    peer_benchmark: PeerBenchmarkAnalysis
    scorecard: FundamentalPillarsScorecard
    synthesis: ExecutiveFundamentalSynthesis
    analysis_timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metadata": self.metadata.to_dict(),
            "dupont_analysis": self.dupont_analysis.to_dict(),
            "forensics": self.forensics.to_dict(),
            "peer_benchmark": self.peer_benchmark.to_dict(),
            "scorecard": self.scorecard.to_dict(),
            "synthesis": self.synthesis.to_dict(),
            "analysis_timestamp": self.analysis_timestamp.isoformat(),
        }
