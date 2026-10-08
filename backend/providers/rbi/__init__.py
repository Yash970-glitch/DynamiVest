"""
RBI (Reserve Bank of India) Provider Module
Handles official Indian benchmark yields and interest rate data ingestion.
"""

from backend.providers.rbi.gsec_client import RBIGSecClient

__all__ = ["RBIGSecClient"]
