"""
Unit Tests for RBI 10-Year G-Sec Benchmark Yield Provider & Risk-Free Rate Pipeline
"""

import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

from backend.providers.rbi.gsec_client import RBIGSecClient


class TestRBIGSecClient(unittest.TestCase):
    """Test suite for RBI G-Sec Provider Client."""

    def setUp(self):
        self.client = RBIGSecClient()

    def test_parse_observation_date(self):
        """Test date string parsing from RBI bulletins."""
        self.assertEqual(self.client._parse_observation_date("2026", "Sep. 25"), date(2026, 9, 25))
        self.assertEqual(self.client._parse_observation_date("2025", "Aug 28"), date(2025, 8, 28))
        self.assertEqual(self.client._parse_observation_date("2021", "Dec. 10"), date(2021, 12, 10))
        self.assertEqual(self.client._parse_observation_date("2020", "Jan. 03"), date(2020, 1, 3))
        # Invalid cases
        self.assertIsNone(self.client._parse_observation_date("2026", "Invalid"))
        self.assertIsNone(self.client._parse_observation_date("1850", "Sep. 25"))

    def test_parse_yield_value(self):
        """Test yield percentage extraction and bounds validation."""
        self.assertEqual(self.client._parse_yield_value("7.14"), 7.14)
        self.assertEqual(self.client._parse_yield_value("6.60%"), 6.60)
        self.assertEqual(self.client._parse_yield_value("5.8400"), 5.84)
        # Out of realistic bounds or non-numeric
        self.assertIsNone(self.client._parse_yield_value("-1.5"))
        self.assertIsNone(self.client._parse_yield_value("0.0"))
        self.assertIsNone(self.client._parse_yield_value("45.0"))
        self.assertIsNone(self.client._parse_yield_value(".."))
        self.assertIsNone(self.client._parse_yield_value("N/A"))

    def test_parse_table_dates_and_yields_style1(self):
        """Test parsing HTML where year is in Item/Week Ended row."""
        html_sample = """
        <html>
        <body>
            <table>
                <tr><td colspan="7">Header</td></tr>
                <tr>
                    <td>Item/Week Ended</td>
                    <td colspan="1">2025</td>
                    <td colspan="2">2026</td>
                </tr>
                <tr>
                    <td>Sep. 26</td>
                    <td>Aug. 28</td>
                    <td>Sep. 25</td>
                </tr>
                <tr>
                    <td>Policy Repo Rate</td>
                    <td>5.50</td>
                    <td>5.25</td>
                    <td>5.25</td>
                </tr>
                <tr>
                    <td>10-Year G-Sec Par Yield (FBIL)</td>
                    <td>6.60</td>
                    <td>6.92</td>
                    <td>7.14</td>
                </tr>
            </table>
        </body>
        </html>
        """
        rates = self.client._parse_table_dates_and_yields(html_sample, source_label="TEST_NSDP")
        self.assertEqual(len(rates), 3)
        self.assertEqual(rates[0]["yield_date"], date(2025, 9, 26))
        self.assertEqual(rates[0]["yield_percent"], 6.60)
        self.assertEqual(rates[1]["yield_date"], date(2026, 8, 28))
        self.assertEqual(rates[1]["yield_percent"], 6.92)
        self.assertEqual(rates[2]["yield_date"], date(2026, 9, 25))
        self.assertEqual(rates[2]["yield_percent"], 7.14)

    def test_parse_table_dates_and_yields_style2(self):
        """Test parsing HTML where year row is immediately above Item/Week Ended row."""
        html_sample = """
        <html>
        <body>
            <table>
                <tr>
                    <td></td>
                    <td colspan="1">2025</td>
                    <td colspan="2">2026</td>
                </tr>
                <tr>
                    <td>Item/Week Ended</td>
                    <td>Jan. 24</td>
                    <td>Jan. 16</td>
                    <td>Jan. 23</td>
                </tr>
                <tr>
                    <td>10-Year G-Sec Par Yield (FBIL)</td>
                    <td>6.74</td>
                    <td>6.75</td>
                    <td>6.74</td>
                </tr>
            </table>
        </body>
        </html>
        """
        rates = self.client._parse_table_dates_and_yields(html_sample, source_label="TEST_WSS")
        self.assertEqual(len(rates), 3)
        self.assertEqual(rates[0]["yield_date"], date(2025, 1, 24))
        self.assertEqual(rates[0]["yield_percent"], 6.74)
        self.assertEqual(rates[1]["yield_date"], date(2026, 1, 16))
        self.assertEqual(rates[1]["yield_percent"], 6.75)
        self.assertEqual(rates[2]["yield_date"], date(2026, 1, 23))
        self.assertEqual(rates[2]["yield_percent"], 6.74)

    def test_forward_fill_rate_query(self):
        """Test get_rate_for_date retrieves the latest prior rate using mock connection."""
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cur
        mock_cur.fetchone.return_value = (Decimal("7.1400"),)

        rate = self.client.get_rate_for_date(date(2026, 9, 28), tenor="10Y", conn=mock_conn)
        self.assertEqual(rate, Decimal("7.1400"))
        # Verify SQL query
        query_executed = mock_cur.execute.call_args[0][0]
        self.assertIn("ORDER BY yield_date DESC", query_executed)
        self.assertIn("LIMIT 1", query_executed)


if __name__ == "__main__":
    unittest.main()
