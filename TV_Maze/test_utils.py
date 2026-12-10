"""Tests for ShowScout formatting helpers."""

import unittest

from .utils import clean_html, format_date, format_local_airtime


class FormattingTests(unittest.TestCase):
    def test_clean_html_removes_tags_and_collapses_whitespace(self):
        self.assertEqual(
            clean_html("<p>Two <b>words</b>.</p>"),
            "Two words.",
        )

    def test_clean_html_returns_empty_for_missing_summary(self):
        self.assertEqual(clean_html(None), "")

    def test_clean_html_ignores_script_and_style_contents(self):
        summary = "<p>Visible</p><script>hidden()</script><style>.x{}</style>"
        self.assertEqual(clean_html(summary), "Visible")

    def test_format_date_handles_missing_and_valid_values(self):
        self.assertEqual(format_date(None), "Unknown")
        self.assertEqual(format_date("2008-01-20"), "20 Jan 2008")

    def test_format_date_preserves_invalid_values(self):
        self.assertEqual(format_date("not-a-date"), "not-a-date")

    def test_format_local_airtime_handles_missing_value(self):
        self.assertEqual(format_local_airtime(None), "Date TBA")


if __name__ == "__main__":
    unittest.main()
