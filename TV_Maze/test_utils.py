"""Tests for ShowScout formatting helpers."""

from .utils import clean_html, format_date, format_local_airtime


def test_clean_html_removes_tags():
    assert clean_html("<p>Two <b>words</b>.</p>") == "Two words."


def test_format_date_handles_missing_value():
    assert format_date(None) == "Unknown"
    assert format_date("2008-01-20") == "20 Jan 2008"


def test_format_local_airtime_handles_missing_value():
    assert format_local_airtime(None) == "Date TBA"
