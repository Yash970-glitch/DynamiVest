"""
Persistent Agent Output & Evidence Store

Stores and retrieves machine-readable analysis snapshots for the four specialist agents:
1. Fundamental Agent
2. Technical Agent
3. News Agent
4. Market Intelligence Agent

Guarantees append-only versioning (no overwriting) and provides access-optimized
lookup for downstream multi-agent synthesis (Risk & Reward Agent).
"""

import json
import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Dict, Any, List, Optional

from backend.database.connection import get_connection

logger = logging.getLogger(__name__)


def _json_serial(obj):
    """JSON serializer for objects not serializable by default json code."""
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    raise TypeError(f"Type {type(obj)} not serializable")


class AgentEvidenceStore:
    """Persistent storage and retrieval gateway for specialist agent analyses."""

    def __init__(self, connection=None):
        self._external_conn = connection is not None
        self.connection = connection or get_connection()

    def _ensure_connection(self):
        if self.connection is None or getattr(self.connection, "closed", 0) != 0:
            self.connection = get_connection()

    def save_analysis(
        self,
        entity_id: str,
        agent_type: str,
        structured_output: Dict[str, Any],
        data_as_of: date,
        company_id: Optional[int] = None,
        entity_type: str = "COMPANY",
        agent_version: str = "1.0",
        confidence_score: Optional[float] = None,
        input_lineage: Optional[Dict[str, Any]] = None,
        status: str = "COMPLETED",
        pit_as_of: Optional[date] = None,
    ) -> int:
        """
        Appends an immutable analysis snapshot to agent_analyses.
        Never overwrites previous historical records.
        Returns the generated analysis_id.
        """
        self._ensure_connection()
        norm_entity_id = entity_id.strip().upper()
        norm_agent_type = agent_type.strip().upper()
        norm_entity_type = entity_type.strip().upper()

        input_lineage = dict(input_lineage or {})
        if pit_as_of is not None:
            input_lineage["pit_as_of"] = pit_as_of.isoformat()

        # Resolve company_id if entity_type is COMPANY and company_id not passed
        cursor = self.connection.cursor()
        try:
            if norm_entity_type == "COMPANY" and company_id is None:
                cursor.execute(
                    "SELECT company_id FROM companies WHERE UPPER(symbol) = %s LIMIT 1;",
                    (norm_entity_id,),
                )
                c_row = cursor.fetchone()
                if c_row:
                    company_id = c_row[0]

            json_output = json.dumps(structured_output, default=_json_serial)
            json_lineage = json.dumps(input_lineage, default=_json_serial)

            cursor.execute(
                """
                INSERT INTO agent_analyses (
                    entity_type,
                    entity_id,
                    company_id,
                    agent_type,
                    agent_version,
                    analysis_timestamp,
                    data_as_of,
                    input_lineage,
                    structured_output,
                    confidence_score,
                    status,
                    created_at
                )
                VALUES (%s, %s, %s, %s, %s, CURRENT_TIMESTAMP, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
                RETURNING analysis_id;
                """,
                (
                    norm_entity_type,
                    norm_entity_id,
                    company_id,
                    norm_agent_type,
                    agent_version,
                    data_as_of,
                    json_lineage,
                    json_output,
                    confidence_score,
                    status,
                ),
            )
            analysis_id = cursor.fetchone()[0]
            self.connection.commit()
            logger.info(
                "Persisted %s analysis snapshot #%d for %s (as_of: %s)",
                norm_agent_type,
                analysis_id,
                norm_entity_id,
                data_as_of,
            )
            return analysis_id
        except Exception:
            self.connection.rollback()
            raise
        finally:
            cursor.close()

    def get_latest_analysis(
        self,
        entity_id: str,
        agent_type: str,
        entity_type: str = "COMPANY",
        max_age_days: Optional[int] = None,
        as_of_date: Optional[date] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Retrieves the latest valid analysis for an entity from latest_agent_analyses view.
        Optionally filters out snapshots older than max_age_days.

        When as_of_date is given, only snapshots produced by a point-in-time run for
        exactly that date (input_lineage.pit_as_of) are eligible, so a historical
        analysis can never reuse evidence computed with later data.
        """
        self._ensure_connection()
        norm_entity_id = entity_id.strip().upper()
        norm_agent_type = agent_type.strip().upper()
        norm_entity_type = entity_type.strip().upper()

        cursor = self.connection.cursor()
        try:
            query = """
                SELECT 
                    analysis_id,
                    entity_type,
                    entity_id,
                    company_id,
                    agent_type,
                    agent_version,
                    analysis_timestamp,
                    data_as_of,
                    confidence_score,
                    structured_output,
                    input_lineage,
                    created_at
                FROM agent_analyses
                WHERE entity_type = %s 
                  AND entity_id = %s 
                  AND agent_type = %s
                  AND status = 'COMPLETED'
                  AND (input_lineage->>'pit_as_of') IS NULL
                ORDER BY analysis_timestamp DESC
                LIMIT 1;
                """
            # Live lookups never reuse snapshots from historical (point-in-time) runs
            params: tuple = (norm_entity_type, norm_entity_id, norm_agent_type)
            if as_of_date is not None:
                query = """
                SELECT
                    analysis_id, entity_type, entity_id, company_id, agent_type, agent_version,
                    analysis_timestamp, data_as_of, confidence_score, structured_output,
                    input_lineage, created_at
                FROM agent_analyses
                WHERE entity_type = %s
                  AND entity_id = %s
                  AND agent_type = %s
                  AND status = 'COMPLETED'
                  AND input_lineage->>'pit_as_of' = %s
                ORDER BY analysis_timestamp DESC
                LIMIT 1;
                """
                params = params + (as_of_date.isoformat(),)
            cursor.execute(query, params)
            row = cursor.fetchone()
            if not row:
                return None

            (
                analysis_id,
                e_type,
                e_id,
                c_id,
                a_type,
                a_version,
                ts,
                data_as_of,
                confidence,
                output,
                lineage,
                created_at,
            ) = row

            # Check max_age_days if specified
            if max_age_days is not None and as_of_date is None:
                age_days = (datetime.now(ts.tzinfo) - ts).days
                if age_days > max_age_days:
                    logger.debug(
                        "Analysis for %s (%s) is %d days old (exceeds max_age_days=%d)",
                        norm_entity_id,
                        norm_agent_type,
                        age_days,
                        max_age_days,
                    )
                    return None

            return {
                "analysis_id": analysis_id,
                "entity_type": e_type,
                "entity_id": e_id,
                "company_id": c_id,
                "agent_type": a_type,
                "agent_version": a_version,
                "analysis_timestamp": ts,
                "data_as_of": data_as_of,
                "confidence_score": float(confidence) if confidence is not None else None,
                "structured_output": output if isinstance(output, dict) else json.loads(output),
                "input_lineage": lineage if isinstance(lineage, dict) else json.loads(lineage),
                "created_at": created_at,
            }
        finally:
            cursor.close()

    def get_latest_bundle(
        self,
        entity_id: str,
        agents: Optional[List[str]] = None,
        entity_type: str = "COMPANY",
        max_age_days: Optional[int] = None,
        as_of_date: Optional[date] = None,
    ) -> Dict[str, Optional[Dict[str, Any]]]:
        """
        Retrieves a multi-agent evidence bundle for downstream synthesis (Risk & Reward).
        Defaults to retrieving all 4 specialist agents:
        ['FUNDAMENTAL', 'TECHNICAL', 'NEWS', 'MARKET_INTELLIGENCE'].
        """
        if agents is None:
            agents = ["FUNDAMENTAL", "TECHNICAL", "NEWS", "MARKET_INTELLIGENCE"]

        bundle: Dict[str, Optional[Dict[str, Any]]] = {}
        for ag in agents:
            # Market intelligence is market-wide: the market agent always saves it
            # under MARKET/MARKET, so a company bundle must look it up there.
            if ag == "MARKET_INTELLIGENCE":
                lookup_entity_type, lookup_entity_id = "MARKET", "MARKET"
            else:
                lookup_entity_type, lookup_entity_id = entity_type, entity_id
            bundle[ag] = self.get_latest_analysis(
                entity_id=lookup_entity_id,
                agent_type=ag,
                entity_type=lookup_entity_type,
                max_age_days=max_age_days,
                as_of_date=as_of_date,
            )

        return bundle

    def get_analysis(self, analysis_id: int) -> Optional[Dict[str, Any]]:
        """One snapshot by id (used to resolve citations)."""
        self._ensure_connection()
        cursor = self.connection.cursor()
        try:
            cursor.execute(
                """
                SELECT analysis_id, entity_type, entity_id, company_id, agent_type, agent_version,
                       analysis_timestamp, data_as_of, confidence_score, structured_output, input_lineage
                FROM agent_analyses WHERE analysis_id = %s
                """,
                (analysis_id,),
            )
            r = cursor.fetchone()
            if not r:
                return None
            return {
                "analysis_id": r[0], "entity_type": r[1], "entity_id": r[2], "company_id": r[3],
                "agent_type": r[4], "agent_version": r[5], "analysis_timestamp": r[6], "data_as_of": r[7],
                "confidence_score": float(r[8]) if r[8] is not None else None,
                "structured_output": r[9] if isinstance(r[9], dict) else json.loads(r[9]),
                "input_lineage": r[10] if isinstance(r[10], dict) else json.loads(r[10] or "{}"),
            }
        finally:
            cursor.close()

    def get_historical_analyses(
        self,
        entity_id: str,
        agent_type: str,
        entity_type: str = "COMPANY",
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        """
        Retrieves chronological historical snapshots for audit and backtest inspection.
        Ordered latest first.
        """
        self._ensure_connection()
        norm_entity_id = entity_id.strip().upper()
        norm_agent_type = agent_type.strip().upper()
        norm_entity_type = entity_type.strip().upper()

        cursor = self.connection.cursor()
        try:
            cursor.execute(
                """
                SELECT 
                    analysis_id,
                    entity_type,
                    entity_id,
                    company_id,
                    agent_type,
                    agent_version,
                    analysis_timestamp,
                    data_as_of,
                    confidence_score,
                    structured_output,
                    input_lineage,
                    status,
                    created_at
                FROM agent_analyses
                WHERE entity_type = %s 
                  AND entity_id = %s 
                  AND agent_type = %s
                ORDER BY analysis_timestamp DESC
                LIMIT %s;
                """,
                (norm_entity_type, norm_entity_id, norm_agent_type, limit),
            )
            rows = cursor.fetchall()
            results = []
            for r in rows:
                results.append({
                    "analysis_id": r[0],
                    "entity_type": r[1],
                    "entity_id": r[2],
                    "company_id": r[3],
                    "agent_type": r[4],
                    "agent_version": r[5],
                    "analysis_timestamp": r[6],
                    "data_as_of": r[7],
                    "confidence_score": float(r[8]) if r[8] is not None else None,
                    "structured_output": r[9] if isinstance(r[9], dict) else json.loads(r[9]),
                    "input_lineage": r[10] if isinstance(r[10], dict) else json.loads(r[10]),
                    "status": r[11],
                    "created_at": r[12],
                })
            return results
        finally:
            cursor.close()

    def close(self):
        if not self._external_conn and self.connection:
            self.connection.close()
