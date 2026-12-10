"""Formatting helpers for ShowScout."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from html.parser import HTMLParser


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._ignored_tags: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self._ignored_tags.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if self._ignored_tags and self._ignored_tags[-1] == tag:
            self._ignored_tags.pop()

    def handle_data(self, data: str) -> None:
        if not self._ignored_tags:
            self.parts.append(data)


def clean_html(value: str | None) -> str:
    """Convert TVmaze HTML summary text to plain text."""
    if not value:
        return ""
    parser = _TextExtractor()
    parser.feed(value)
    return re.sub(r"\s+", " ", "".join(parser.parts)).strip()


def format_date(value: str | None) -> str:
    """Format an ISO date for display."""
    if not value:
        return "Unknown"
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").strftime("%d %b %Y")
    except ValueError:
        return value


def format_local_airtime(value: str | None) -> str:
    """Convert an ISO air time to the viewer's local timezone."""
    if not value:
        return "Date TBA"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone().strftime("%a, %d %b %Y at %H:%M")
    except ValueError:
        return value
