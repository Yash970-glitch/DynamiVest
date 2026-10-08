"""
Data Availability Service

Pre-analysis verification service that inspects actual data coverage,
freshness SLAs, and pending ETL requests before specialist agents run.
"""

from dataclasses import dataclass, asdict
from datetime import date, datetime, timedelta
from typing import Dict, Any, Optional

from backend.database.connection import get_connection
from backend.agents.common.freshness_policy import FreshnessPolicy, DEFAULT_FRESHNESS_POLICIES


@dataclass
class AvailabilityReport:
    """Detailed audit report on dataset coverage and readiness."""
    dataset: str
    entity_id: str
    status: str  # 'AVAILABLE', 'PARTIALLY_AVAILABLE', 'STALE', 'MISSING', 'PENDING_REQUEST'
    is_ready: bool
    observation_count: int
    earliest_date: Optional[date]
    latest_date: Optional[date]
    staleness_days: Optional[int]
    active_request_id: Optional[str] = None
    message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class DataAvailabilityService:
    """Service to evaluate dataset completeness and staleness against configured SLAs."""

    def __init__(self, connection=None, freshness_policy: Optional[FreshnessPolicy] = None):
        self._external_conn = connection is not None
        self.connection = connection or get_connection()
        self.freshness_policy = freshness_policy or FreshnessPolicy()

    def _ensure_connection(self):
        if self.connection is None or getattr(self.connection, "closed", 0) != 0:
            self.connection = get_connection()

    def check_availability(
        self,
        entity_id: str,
        dataset: str,
        entity_type: str = "COMPANY",
        timeframe: str = "1D",
        as_of_date: Optional[date] = None,
    ) -> AvailabilityReport:
        """
        Audits actual table records, date ranges, freshness, and pending requests.
        Returns an AvailabilityReport.
        """
        self._ensure_connection()
        norm_entity = entity_id.strip().upper()
        norm_dataset = dataset.strip().lower()
        as_of = as_of_date or date.today()

        cursor = self.connection.cursor()
        try:
            # 1. Check if an active ETL request is already running for this dataset
            cursor.execute(
                """
                SELECT request_id, status 
                FROM data_requests
                WHERE entity_id = %s 
                  AND dataset = %s 
                  AND status IN ('PENDING', 'PROCESSING')
                LIMIT 1;
                """,
                (norm_entity, norm_dataset),
            )
            req_row = cursor.fetchone()
            if req_row:
                return AvailabilityReport(
                    dataset=norm_dataset,
                    entity_id=norm_entity,
                    status="PENDING_REQUEST",
                    is_ready=False,
                    observation_count=0,
                    earliest_date=None,
                    latest_date=None,
                    staleness_days=None,
                    active_request_id=str(req_row[0]),
                    message=f"An ETL request ({req_row[1]}) is already active for {norm_entity} {norm_dataset}.",
                )

            # 2. Resolve company_id if entity_type is COMPANY (and dataset is company-specific)
            company_id = None
            if entity_type.upper() == "COMPANY" and norm_dataset not in ("risk_free_rates", "market_index_features"):
                cursor.execute(
                    """
                    SELECT company_id FROM companies 
                    WHERE UPPER(symbol) = %s 
                       OR symbol ILIKE %s
                       OR company_name ILIKE %s
                    LIMIT 1;
                    """,
                    (norm_entity, f"%{norm_entity}%", f"%{norm_entity}%"),
                )
                c_row = cursor.fetchone()
                if not c_row:
                    return AvailabilityReport(
                        dataset=norm_dataset,
                        entity_id=norm_entity,
                        status="MISSING",
                        is_ready=False,
                        observation_count=0,
                        earliest_date=None,
                        latest_date=None,
                        staleness_days=None,
                        message=f"Company entity '{norm_entity}' is not registered in the database.",
                    )
                company_id = c_row[0]

            # 3. Query dataset specifics
            if norm_dataset == "price_history":
                return self._check_price_history(cursor, company_id, norm_entity, timeframe, as_of)

            elif norm_dataset == "technical_features":
                return self._check_technical_features(cursor, company_id, norm_entity, timeframe, as_of)

            elif norm_dataset in ("financial_statements", "income_statement"):
                return self._check_financial_statements(cursor, company_id, norm_entity, as_of)

            elif norm_dataset == "fundamental_features":
                return self._check_fundamental_features(cursor, company_id, norm_entity, as_of)

            elif norm_dataset == "news":
                return self._check_news(cursor, norm_entity, as_of)

            elif norm_dataset == "market_index_features":
                return self._check_market_index_features(cursor, as_of)

            elif norm_dataset == "risk_free_rates":
                return self._check_risk_free_rates(cursor, as_of)

            else:
                return AvailabilityReport(
                    dataset=norm_dataset,
                    entity_id=norm_entity,
                    status="MISSING",
                    is_ready=False,
                    observation_count=0,
                    earliest_date=None,
                    latest_date=None,
                    staleness_days=None,
                    message=f"Unsupported dataset '{norm_dataset}'.",
                )

        finally:
            cursor.close()

    def _check_price_history(self, cursor, company_id, entity_id, timeframe, as_of):
        cursor.execute(
            """
            SELECT COUNT(*), MIN(candle_datetime::date), MAX(candle_datetime::date)
            FROM price_history
            WHERE company_id = %s AND LOWER(timeframe) = LOWER(%s);
            """,
            (company_id, timeframe),
        )
        cnt, earliest, latest = cursor.fetchone()
        if not cnt or cnt == 0:
            return AvailabilityReport(
                dataset="price_history",
                entity_id=entity_id,
                status="MISSING",
                is_ready=False,
                observation_count=0,
                earliest_date=None,
                latest_date=None,
                staleness_days=None,
                message=f"No price history records found for {entity_id}.",
            )

        staleness = (as_of - latest).days
        is_fresh = self.freshness_policy.is_fresh("price_history", staleness)

        if not is_fresh:
            status = "STALE"
            is_ready = False
            msg = f"Price history for {entity_id} is stale by {staleness} days (latest: {latest})."
        elif cnt < 30:
            status = "PARTIALLY_AVAILABLE"
            is_ready = False
            msg = f"Insufficient price history observations ({cnt} < 30 minimum for technical indicators)."
        else:
            status = "AVAILABLE"
            is_ready = True
            msg = f"Price history complete ({cnt} candles, latest: {latest})."

        return AvailabilityReport(
            dataset="price_history",
            entity_id=entity_id,
            status=status,
            is_ready=is_ready,
            observation_count=cnt,
            earliest_date=earliest,
            latest_date=latest,
            staleness_days=staleness,
            message=msg,
        )

    def _check_technical_features(self, cursor, company_id, entity_id, timeframe, as_of):
        cursor.execute(
            """
            SELECT COUNT(*), MIN(feature_date), MAX(feature_date)
            FROM technical_features
            WHERE company_id = %s AND LOWER(timeframe) = LOWER(%s);
            """,
            (company_id, timeframe),
        )
        cnt, earliest, latest = cursor.fetchone()
        if not cnt or cnt == 0:
            return AvailabilityReport(
                dataset="technical_features",
                entity_id=entity_id,
                status="MISSING",
                is_ready=False,
                observation_count=0,
                earliest_date=None,
                latest_date=None,
                staleness_days=None,
                message=f"No technical features computed for {entity_id}.",
            )

        staleness = (as_of - latest).days
        is_fresh = self.freshness_policy.is_fresh("technical_features", staleness)
        status = "AVAILABLE" if is_fresh else "STALE"

        return AvailabilityReport(
            dataset="technical_features",
            entity_id=entity_id,
            status=status,
            is_ready=is_fresh,
            observation_count=cnt,
            earliest_date=earliest,
            latest_date=latest,
            staleness_days=staleness,
            message=f"Technical features status: {status} (latest: {latest}).",
        )

    def _check_financial_statements(self, cursor, company_id, entity_id, as_of):
        cursor.execute(
            """
            SELECT COUNT(*), MIN(fiscal_year), MAX(fiscal_year), MAX(end_date)
            FROM income_statement
            WHERE company_id = %s;
            """,
            (company_id,),
        )
        cnt, min_yr, max_yr, latest_end = cursor.fetchone()
        if not cnt or cnt == 0:
            return AvailabilityReport(
                dataset="financial_statements",
                entity_id=entity_id,
                status="MISSING",
                is_ready=False,
                observation_count=0,
                earliest_date=None,
                latest_date=None,
                staleness_days=None,
                message=f"No financial statement filings found for {entity_id}.",
            )

        staleness = (as_of - latest_end).days if latest_end else 999
        is_fresh = self.freshness_policy.is_fresh("financial_statements", staleness)
        status = "AVAILABLE" if is_fresh else "STALE"

        return AvailabilityReport(
            dataset="financial_statements",
            entity_id=entity_id,
            status=status,
            is_ready=is_fresh,
            observation_count=cnt,
            earliest_date=date(min_yr, 1, 1) if min_yr else None,
            latest_date=latest_end,
            staleness_days=staleness,
            message=f"Financial statements status: {status} ({cnt} statements, latest filing: {latest_end}).",
        )

    def _check_fundamental_features(self, cursor, company_id, entity_id, as_of):
        cursor.execute(
            """
            SELECT COUNT(*), MIN(fiscal_year), MAX(fiscal_year), MAX(as_of_date)
            FROM fundamental_features
            WHERE company_id = %s;
            """,
            (company_id,),
        )
        cnt, min_yr, max_yr, latest_as_of = cursor.fetchone()
        if not cnt or cnt == 0:
            return AvailabilityReport(
                dataset="fundamental_features",
                entity_id=entity_id,
                status="MISSING",
                is_ready=False,
                observation_count=0,
                earliest_date=None,
                latest_date=None,
                staleness_days=None,
                message=f"No fundamental features calculated for {entity_id}.",
            )

        staleness = (as_of - latest_as_of).days if latest_as_of else 999
        is_fresh = self.freshness_policy.is_fresh("fundamental_features", staleness)
        status = "AVAILABLE" if is_fresh else "STALE"

        return AvailabilityReport(
            dataset="fundamental_features",
            entity_id=entity_id,
            status=status,
            is_ready=is_fresh,
            observation_count=cnt,
            earliest_date=date(min_yr, 1, 1) if min_yr else None,
            latest_date=latest_as_of,
            staleness_days=staleness,
            message=f"Fundamental features status: {status} (latest: {latest_as_of}).",
        )

    def _check_news(self, cursor, entity_id, as_of):
        cursor.execute(
            """
            SELECT COUNT(*), MIN(published_at::date), MAX(published_at::date)
            FROM news_articles
            WHERE query_key ILIKE %s;
            """,
            (f"%{entity_id}%",),
        )
        cnt, earliest, latest = cursor.fetchone()
        if not cnt or cnt == 0:
            return AvailabilityReport(
                dataset="news",
                entity_id=entity_id,
                status="MISSING",
                is_ready=False,
                observation_count=0,
                earliest_date=None,
                latest_date=None,
                staleness_days=None,
                message=f"No cached news articles found for {entity_id}.",
            )

        staleness = (as_of - latest).days if latest else 999
        is_fresh = self.freshness_policy.is_fresh("news", staleness)
        status = "AVAILABLE" if is_fresh else "STALE"

        return AvailabilityReport(
            dataset="news",
            entity_id=entity_id,
            status=status,
            is_ready=is_fresh,
            observation_count=cnt,
            earliest_date=earliest,
            latest_date=latest,
            staleness_days=staleness,
            message=f"News status: {status} ({cnt} articles, latest: {latest}).",
        )

    def _check_market_index_features(self, cursor, as_of):
        cursor.execute(
            """
            SELECT COUNT(*), MIN(feature_date), MAX(feature_date)
            FROM market_index_features;
            """
        )
        cnt, earliest, latest = cursor.fetchone()
        if not cnt or cnt == 0:
            return AvailabilityReport(
                dataset="market_index_features",
                entity_id="MARKET",
                status="MISSING",
                is_ready=False,
                observation_count=0,
                earliest_date=None,
                latest_date=None,
                staleness_days=None,
                message="No market index features computed.",
            )

        staleness = (as_of - latest).days if latest else 999
        is_fresh = self.freshness_policy.is_fresh("market_index_features", staleness)
        status = "AVAILABLE" if is_fresh else "STALE"

        return AvailabilityReport(
            dataset="market_index_features",
            entity_id="MARKET",
            status=status,
            is_ready=is_fresh,
            observation_count=cnt,
            earliest_date=earliest,
            latest_date=latest,
            staleness_days=staleness,
            message=f"Market index features: {status} (latest: {latest}).",
        )

    def _check_risk_free_rates(self, cursor, as_of):
        cursor.execute(
            """
            SELECT COUNT(*), MIN(yield_date), MAX(yield_date)
            FROM risk_free_rates
            WHERE instrument = 'GSEC' AND tenor = '10Y';
            """
        )
        cnt, earliest, latest = cursor.fetchone()
        if not cnt or cnt == 0:
            return AvailabilityReport(
                dataset="risk_free_rates",
                entity_id="10Y_GSEC",
                status="MISSING",
                is_ready=False,
                observation_count=0,
                earliest_date=None,
                latest_date=None,
                staleness_days=None,
                message="No G-Sec risk-free rate benchmarks found.",
            )

        staleness = (as_of - latest).days if latest else 999
        is_fresh = self.freshness_policy.is_fresh("risk_free_rates", staleness)
        status = "AVAILABLE" if is_fresh else "STALE"

        return AvailabilityReport(
            dataset="risk_free_rates",
            entity_id="10Y_GSEC",
            status=status,
            is_ready=is_fresh,
            observation_count=cnt,
            earliest_date=earliest,
            latest_date=latest,
            staleness_days=staleness,
            message=f"Risk-free rate status: {status} ({cnt} observations, latest: {latest}).",
        )

    def close(self):
        if not self._external_conn and self.connection:
            self.connection.close()
