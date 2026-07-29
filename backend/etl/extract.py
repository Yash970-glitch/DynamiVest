"""
Generic ETL Extractor
"""

from typing import Any


class Extractor:

    def __init__(self, provider):
        self.provider = provider

    def extract(self, *args, **kwargs) -> Any:
        """
        Extract raw data from provider.
        """
        return self.provider(*args, **kwargs)