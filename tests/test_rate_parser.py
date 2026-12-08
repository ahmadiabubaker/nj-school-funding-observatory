"""Regression checks for published SPR proficiency values."""

import unittest

from scripts.loaders.common import parse_rate


class RateParserTest(unittest.TestCase):
    def test_numeric_ten_is_not_suppressed(self):
        for value in (10, 10.0, "10", "10%", "10.0"):
            with self.subTest(value=value):
                self.assertEqual(parse_rate(value), (10.0, None))

    def test_published_suppression_tokens_are_missing(self):
        for value in ("<10%", " * ", "N", "Fewer than 10 testers"):
            with self.subTest(value=value):
                rate, reason = parse_rate(value)
                self.assertIsNone(rate)
                self.assertIsNotNone(reason)

    def test_blank_and_fractional_rate(self):
        self.assertEqual(parse_rate(""), (None, "<blank>"))
        self.assertEqual(parse_rate("51.4%"), (51.4, None))


if __name__ == "__main__":
    unittest.main()
