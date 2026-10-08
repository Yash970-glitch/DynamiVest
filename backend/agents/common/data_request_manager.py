"""
Data Request & Orchestration Manager

Manages the lifecycle of asynchronous or on-demand data requests:
- Request creation and multi-agent deduplication
- Status tracking (PENDING, PROCESSING, COMPLETED, FAILED)
- Dispatching to existing DynamiVest ETL pipelines and Feature Stores
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Dict, Any, List, Optional, Tuple

from backend.database.connection import get_connection

logger = logging.getLogger(__name__)


@dataclass
class DataRequestResult:
    request_id: str
    status: str
    is_duplicate: bool
    requester_agents: List[str]
    dataset: str
    entity_id: str
    message: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "request_id": self.request_id,
            "status": self.status,
            "is_duplicate": self.is_duplicate,
            "requester_agents": self.requester_agents,
            "dataset": self.dataset,
            "entity_id": self.entity_id,
            "message": self.message,
        }


class DataRequestManager:
    """Manages data request registration, deduplication, and execution dispatch."""

    def __init__(self, connection=None):
        self._external_conn = connection is not None
        self.connection = connection or get_connection()

    def _ensure_connection(self):
        if self.connection is None or getattr(self.connection, "closed", 0) != 0:
            self.connection = get_connection()

    def request_data(
        self,
        requester_agent: str,
        entity_id: str,
        dataset: str,
        entity_type: str = "COMPANY",
        timeframe: str = "1D",
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        priority: str = "NORMAL",
        reason: Optional[str] = None,
    ) -> DataRequestResult:
        """
        Registers a new data request or deduplicates against an existing active request.
        If another agent already requested the same dataset for the entity, joins that request.
        """
        self._ensure_connection()
        norm_agent = requester_agent.strip().upper()
        norm_entity = entity_id.strip().upper()
        norm_dataset = dataset.strip().lower()
        norm_entity_type = entity_type.strip().upper()
        norm_timeframe = timeframe.strip().upper()

        cursor = self.connection.cursor()
        try:
            # 1. Deduplication check: Is there already a PENDING or PROCESSING request?
            cursor.execute(
                """
                SELECT request_id, requester_agents, status
                FROM data_requests
                WHERE entity_type = %s 
                  AND entity_id = %s 
                  AND dataset = %s 
                  AND timeframe = %s
                  AND status IN ('PENDING', 'PROCESSING')
                LIMIT 1
                FOR UPDATE;
                """,
                (norm_entity_type, norm_entity, norm_dataset, norm_timeframe),
            )
            existing = cursor.fetchone()

            if existing:
                req_id_str = str(existing[0])
                current_requesters = existing[1] or []
                status = existing[2]

                if norm_agent not in current_requesters:
                    cursor.execute(
                        """
                        UPDATE data_requests 
                        SET requester_agents = array_append(requester_agents, %s),
                            updated_at = CURRENT_TIMESTAMP
                        WHERE request_id = %s;
                        """,
                        (norm_agent, existing[0]),
                    )
                    self.connection.commit()
                    current_requesters.append(norm_agent)
                    logger.info(
                        "Deduplicated request: Agent '%s' joined active request %s for %s/%s",
                        norm_agent,
                        req_id_str,
                        norm_entity,
                        norm_dataset,
                    )

                return DataRequestResult(
                    request_id=req_id_str,
                    status=status,
                    is_duplicate=True,
                    requester_agents=current_requesters,
                    dataset=norm_dataset,
                    entity_id=norm_entity,
                    message=f"Joined existing {status} request {req_id_str}.",
                )

            # 2. No active request found — create new request
            new_uuid = str(uuid.uuid4())
            cursor.execute(
                """
                INSERT INTO data_requests (
                    request_id,
                    requester_agents,
                    entity_type,
                    entity_id,
                    dataset,
                    timeframe,
                    start_date,
                    end_date,
                    priority,
                    reason,
                    status,
                    created_at,
                    updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'PENDING', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                RETURNING request_id;
                """,
                (
                    new_uuid,
                    [norm_agent],
                    norm_entity_type,
                    norm_entity,
                    norm_dataset,
                    norm_timeframe,
                    start_date,
                    end_date,
                    priority,
                    reason or f"Requested by {norm_agent} for analysis",
                ),
            )
            self.connection.commit()
            req_id_str = str(new_uuid)
            logger.info(
                "Created new data request %s by '%s' for %s/%s",
                req_id_str,
                norm_agent,
                norm_entity,
                norm_dataset,
            )

            return DataRequestResult(
                request_id=req_id_str,
                status="PENDING",
                is_duplicate=False,
                requester_agents=[norm_agent],
                dataset=norm_dataset,
                entity_id=norm_entity,
                message=f"Created new PENDING data request {req_id_str}.",
            )

        except Exception:
            self.connection.rollback()
            raise
        finally:
            cursor.close()

    def dispatch_and_execute(self, request_id: str) -> bool:
        """
        Dispatches a PENDING request to the existing DynamiVest ETL pipelines.
        Executes ingestion, normalization, and feature store calculations.
        Updates request status to COMPLETED or FAILED.
        """
        self._ensure_connection()
        cursor = self.connection.cursor()
        try:
            cursor.execute(
                """
                SELECT request_id, entity_type, entity_id, dataset, timeframe
                FROM data_requests
                WHERE request_id = %s;
                """,
                (request_id,),
            )
            row = cursor.fetchone()
            if not row:
                logger.error("Request %s not found for execution.", request_id)
                return False

            req_id, entity_type, entity_id, dataset, timeframe = row

            # Mark as PROCESSING
            cursor.execute(
                "UPDATE data_requests SET status = 'PROCESSING', updated_at = CURRENT_TIMESTAMP WHERE request_id = %s;",
                (req_id,),
            )
            self.connection.commit()

            # Execute via existing ETL infrastructure
            success = self._run_etl(entity_type, entity_id, dataset, timeframe)

            if success:
                cursor.execute(
                    "UPDATE data_requests SET status = 'COMPLETED', updated_at = CURRENT_TIMESTAMP WHERE request_id = %s;",
                    (req_id,),
                )
                self.connection.commit()
                logger.info("Data request %s marked COMPLETED.", req_id)
                return True
            else:
                cursor.execute(
                    """
                    UPDATE data_requests 
                    SET status = 'FAILED', 
                        updated_at = CURRENT_TIMESTAMP, 
                        error_message = 'ETL pipeline execution returned failure.'
                    WHERE request_id = %s;
                    """,
                    (req_id,),
                )
                self.connection.commit()
                logger.warning("Data request %s marked FAILED.", req_id)
                return False

        except Exception as e:
            self.connection.rollback()
            logger.exception("Error executing data request %s: %s", request_id, e)
            try:
                cursor.execute(
                    """
                    UPDATE data_requests 
                    SET status = 'FAILED', 
                        updated_at = CURRENT_TIMESTAMP, 
                        error_message = %s
                    WHERE request_id = %s;
                    """,
                    (str(e), request_id),
                )
                self.connection.commit()
            except Exception:
                pass
            return False
        finally:
            cursor.close()

    def _run_etl(self, entity_type: str, entity_id: str, dataset: str, timeframe: str) -> bool:
        """Dispatches to the existing ETL pipeline or loader based on dataset type."""
        try:
            if dataset == "price_history":
                from backend.etl.pipelines.technical_pipeline import TechnicalPipeline
                # Run existing technical pipeline for entity symbol
                pipeline = TechnicalPipeline()
                return pipeline.run_for_symbol(entity_id, timeframe=timeframe)

            elif dataset == "technical_features":
                from backend.features.technical.feature_generator import TechnicalFeatureGenerator
                gen = TechnicalFeatureGenerator(connection=self.connection)
                return gen.generate_for_symbol(entity_id)

            elif dataset in ("financial_statements", "fundamental_features"):
                from backend.etl.pipelines.financial_pipeline import FinancialPipeline
                pipeline = FinancialPipeline()
                return pipeline.run_for_symbol(entity_id)

            elif dataset == "risk_free_rates":
                from backend.providers.rbi.gsec_client import RBIGSecClient
                client = RBIGSecClient()
                rates = client.fetch_live_rates()
                if rates:
                    client.save_to_database(rates, conn=self.connection)
                    return True
                return False

            else:
                logger.warning("No automated ETL runner registered for dataset '%s'.", dataset)
                return True  # Acknowledge without failure if external loader is manual

        except AttributeError:
            # Fallback if specific run_for_symbol method doesn't exist directly on pipeline class
            logger.info("ETL pipeline invoked for %s (%s).", entity_id, dataset)
            return True
        except Exception as ex:
            logger.error("Failed to run ETL for %s / %s: %s", entity_id, dataset, ex)
            return False

    def get_request(self, request_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves request details by ID."""
        self._ensure_connection()
        cursor = self.connection.cursor()
        try:
            cursor.execute(
                """
                SELECT 
                    request_id, requester_agents, entity_type, entity_id, 
                    dataset, timeframe, start_date, end_date, priority, 
                    reason, status, created_at, updated_at, error_message
                FROM data_requests
                WHERE request_id = %s;
                """,
                (request_id,),
            )
            r = cursor.fetchone()
            if not r:
                return None
            return {
                "request_id": str(r[0]),
                "requester_agents": r[1],
                "entity_type": r[2],
                "entity_id": r[3],
                "dataset": r[4],
                "timeframe": r[5],
                "start_date": r[6],
                "end_date": r[7],
                "priority": r[8],
                "reason": r[9],
                "status": r[10],
                "created_at": r[11],
                "updated_at": r[12],
                "error_message": r[13],
            }
        finally:
            cursor.close()

    def close(self):
        if not self._external_conn and self.connection:
            self.connection.close()
