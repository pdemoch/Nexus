from decimal import Decimal
from unittest import TestCase

from explorer import display_value


class DecimalDisplayTests(TestCase):
    def test_zero_and_null(self):
        self.assertEqual(display_value(Decimal("0E-10")), "0")
        self.assertEqual(display_value(Decimal("-0.0000")), "0")
        self.assertIsNone(display_value(None))

    def test_exact_fixed_point(self):
        for number, expected in [
            ("1E-10", "0.0000000001"),
            ("-10.3400000000", "-10.34"),
            ("1000.0000000000", "1000"),
            ("9999999999999999999999.1234567890", "9999999999999999999999.123456789"),
        ]:
            self.assertEqual(display_value(Decimal(number)), expected)

    def test_text_is_preserved(self):
        self.assertEqual(display_value("0E-10"), "0E-10")
        self.assertEqual(display_value("000150"), "000150")
