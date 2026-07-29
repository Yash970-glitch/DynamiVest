"""
Generic ETL Validator
"""


class Validator:

    def validate(self, data):
        """
        Validate extracted data.
        """

        if data is None:
            raise ValueError("No data received.")

        if isinstance(data, dict) and len(data) == 0:
            raise ValueError("Empty response.")

        return True