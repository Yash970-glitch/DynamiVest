"""
Unit Tests for Agent Output & Evidence Store, Data Availability, and Data Request System
"""

import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal

from backend.database.connection import get_connection
from backend.agents.common.evidence_store import AgentEvidenceStore
from backend.agents.common.freshness_policy import FreshnessPolicy
from backend.agents.common.data_availability import DataAvailabilityService
from backend.agents.common.data_request_manager import DataRequestManager


class TestAgentEvidenceStore(unittest.TestCase):
    """Test suite for Agent Evidence Store persistence, versioning, and bundle retrieval."""

    @classmethod
    def setUpClass(cls):
        cls.conn = get_connection()
        cls.store = AgentEvidenceStore(connection=cls.conn)
        cls.test_symbol = "TEST_EVIDENCE_CO"

    def test_01_save_and_retrieve_latest_analysis(self):
        """Test persisting an analysis snapshot and retrieving it via the latest view."""
        sample_output = {
            "symbol": self.test_symbol,
            "trend": "Uptrend",
            "score": 85.5,
            "metrics": {"rsi": 62.4, "ema_alignment": True},
        }

        analysis_id = self.store.save_analysis(
            entity_id=self.test_symbol,
            agent_type="TECHNICAL",
            structured_output=sample_output,
            data_as_of=date(2026, 10, 8),
            confidence_score=0.88,
            input_lineage={"source": "test_fixture", "version": 1},
        )
        self.assertGreater(analysis_id, 0)

        # Retrieve latest
        latest = self.store.get_latest_analysis(
            entity_id=self.test_symbol,
            agent_type="TECHNICAL",
        )
        self.assertIsNotNone(latest)
        self.assertEqual(latest["analysis_id"], analysis_id)
        self.assertEqual(latest["entity_id"], self.test_symbol)
        self.assertEqual(latest["agent_type"], "TECHNICAL")
        self.assertEqual(latest["structured_output"]["trend"], "Uptrend")
        self.assertEqual(latest["confidence_score"], 0.88)

    def test_02_append_only_versioning(self):
        """Test that a new analysis creates a second snapshot without overwriting the previous one."""
        second_output = {
            "symbol": self.test_symbol,
            "trend": "Strong Uptrend",
            "score": 92.0,
            "metrics": {"rsi": 71.0, "ema_alignment": True},
        }

        second_id = self.store.save_analysis(
            entity_id=self.test_symbol,
            agent_type="TECHNICAL",
            structured_output=second_output,
            data_as_of=date(2026, 10, 9),
            agent_version="1.1",
            confidence_score=0.94,
        )
        self.assertGreater(second_id, 0)

        # Verify latest view points to the newest one
        latest = self.store.get_latest_analysis(
            entity_id=self.test_symbol,
            agent_type="TECHNICAL",
        )
        self.assertEqual(latest["analysis_id"], second_id)
        self.assertEqual(latest["agent_version"], "1.1")
        self.assertEqual(latest["structured_output"]["trend"], "Strong Uptrend")

        # Verify historical query returns both snapshots
        history = self.store.get_historical_analyses(
            entity_id=self.test_symbol,
            agent_type="TECHNICAL",
            limit=5,
        )
        self.assertGreaterEqual(len(history), 2)
        history_ids = [h["analysis_id"] for h in history]
        self.assertIn(second_id, history_ids)

    def test_03_multi_agent_evidence_bundle(self):
        """Test retrieving multi-agent evidence bundle for downstream Risk & Reward synthesis."""
        # Save Fundamental snapshot for the same test entity
        self.store.save_analysis(
            entity_id=self.test_symbol,
            agent_type="FUNDAMENTAL",
            structured_output={"health_grade": "A", "piotroski": 8, "overall_score": 82.0},
            data_as_of=date(2026, 10, 8),
            confidence_score=0.82,
        )

        # Save News snapshot
        self.store.save_analysis(
            entity_id=self.test_symbol,
            agent_type="NEWS",
            structured_output={"dominant_direction": "POSITIVE", "net_impact_score": 35.0},
            data_as_of=date(2026, 10, 8),
            confidence_score=0.75,
        )

        bundle = self.store.get_latest_bundle(
            entity_id=self.test_symbol,
            agents=["TECHNICAL", "FUNDAMENTAL", "NEWS"],
        )
        self.assertIn("TECHNICAL", bundle)
        self.assertIn("FUNDAMENTAL", bundle)
        self.assertIn("NEWS", bundle)

        self.assertIsNotNone(bundle["TECHNICAL"])
        self.assertIsNotNone(bundle["FUNDAMENTAL"])
        self.assertIsNotNone(bundle["NEWS"])
        self.assertEqual(bundle["FUNDAMENTAL"]["structured_output"]["health_grade"], "A")
        self.assertEqual(bundle["NEWS"]["structured_output"]["dominant_direction"], "POSITIVE")


class TestDataAvailabilityAndRequests(unittest.TestCase):
    """Test suite for Data Availability Service and Data Request Deduplication."""

    @classmethod
    def setUpClass(cls):
        cls.conn = get_connection()
        cls.avail_service = DataAvailabilityService(connection=cls.conn)
        cls.request_mgr = DataRequestManager(connection=cls.conn)

    def test_01_freshness_policy(self):
        """Test SLA evaluation for fresh vs stale datasets."""
        policy = FreshnessPolicy()
        self.assertTrue(policy.is_fresh("price_history", staleness_days=1))
        self.assertTrue(policy.is_fresh("price_history", staleness_days=3))  # Weekend tolerance
        self.assertFalse(policy.is_fresh("price_history", staleness_days=10))

        self.assertTrue(policy.is_fresh("financial_statements", staleness_days=85))
        self.assertFalse(policy.is_fresh("financial_statements", staleness_days=150))

    def test_02_check_risk_free_rates_availability(self):
        """Verify that G-Sec benchmark rates ingested from RBI are detected as AVAILABLE."""
        report = self.avail_service.check_availability("10Y_GSEC", "risk_free_rates")
        self.assertEqual(report.dataset, "risk_free_rates")
        self.assertTrue(report.is_ready)
        self.assertEqual(report.status, "AVAILABLE")
        self.assertGreater(report.observation_count, 300)

    def test_03_check_missing_company_availability(self):
        """Verify that non-existent company is flagged as MISSING."""
        report = self.avail_service.check_availability("NON_EXISTENT_CO_XYZ", "price_history")
        self.assertEqual(report.status, "MISSING")
        self.assertFalse(report.is_ready)

    def test_04_data_request_deduplication(self):
        """Verify that multiple agents requesting the same dataset share one request."""
        import uuid
        entity = f"DEDUP_{uuid.uuid4().hex[:8]}"

        # Agent 1 creates request
        res1 = self.request_mgr.request_data(
            requester_agent="TECHNICAL",
            entity_id=entity,
            dataset="price_history",
        )
        self.assertFalse(res1.is_duplicate)
        self.assertEqual(res1.status, "PENDING")
        self.assertIn("TECHNICAL", res1.requester_agents)

        # Agent 2 requests the same dataset -> should deduplicate
        res2 = self.request_mgr.request_data(
            requester_agent="FUNDAMENTAL",
            entity_id=entity,
            dataset="price_history",
        )
        self.assertTrue(res2.is_duplicate)
        self.assertEqual(res2.request_id, res1.request_id)
        self.assertIn("TECHNICAL", res2.requester_agents)
        self.assertIn("FUNDAMENTAL", res2.requester_agents)

        # Agent 3 (Risk & Reward) requests the same dataset -> joins the same request
        res3 = self.request_mgr.request_data(
            requester_agent="RISK_REWARD",
            entity_id=entity,
            dataset="price_history",
        )
        self.assertTrue(res3.is_duplicate)
        self.assertEqual(res3.request_id, res1.request_id)
        self.assertIn("RISK_REWARD", res3.requester_agents)

        # Verify request details in database
        req_details = self.request_mgr.get_request(res1.request_id)
        self.assertIsNotNone(req_details)
        self.assertEqual(set(req_details["requester_agents"]), {"TECHNICAL", "FUNDAMENTAL", "RISK_REWARD"})


if __name__ == "__main__":
    unittest.main()
