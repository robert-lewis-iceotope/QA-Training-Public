"""Tests for the where-to-watch card in views.py (no network: TMDB and TVmaze are stubbed)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from dash.development.base_component import Component

    import views
    from watch import DISABLED, OK, UNAVAILABLE, UNMATCHED
except ImportError as exc:  # dash not installed
    raise unittest.SkipTest(f"dash is needed for view tests: {exc}")

PLAIN = {"id": 169, "name": "Breaking Bad", "externals": {"imdb": "tt0903747"}, "webChannel": None}
ORIGINAL = {"id": 44933, "name": "Severance", "webChannel": {"name": "Apple TV", "officialSite": "https://tv.apple.com/", "country": None}}
GB = {
    "link": "https://www.themoviedb.org/tv/1396/watch?locale=GB",
    "flatrate": [{"provider_id": 8, "provider_name": "Netflix", "logo_path": "/n.jpg", "display_priority": 1}],
    "buy": [{"provider_id": 2, "provider_name": "Apple TV Store", "display_priority": None}],
}


def text(node):
    if isinstance(node, str):
        return node
    if isinstance(node, (list, tuple)):
        return "".join(text(n) for n in node if n is not None)
    if isinstance(node, Component):
        return text(getattr(node, "children", None) or "")
    return ""


class WhereToWatchCardTests(unittest.TestCase):
    def card(self, show, status, providers=None):
        return views.where_to_watch_card(show, (status, providers or {}))

    def test_lists_providers_with_credit(self):
        out = text(self.card(PLAIN, OK, GB))
        for part in ("Stream", "Netflix", "Buy", "Apple TV Store", "All options", "JustWatch", "TMDB"):
            self.assertIn(part, out)

    def test_ok_but_nothing_available(self):
        self.assertIn("Not available to stream, rent or buy", text(self.card(PLAIN, OK)))

    def test_unmatched_is_not_an_error(self):
        out = text(self.card(PLAIN, UNMATCHED))
        self.assertIn("No streaming info", out)
        self.assertNotIn("Couldn't load", out)

    def test_unavailable_says_try_later(self):
        self.assertIn("Couldn't load", text(self.card(PLAIN, UNAVAILABLE)))

    def test_disabled_hides_card_without_original(self):
        self.assertIsNone(self.card(PLAIN, DISABLED))

    def test_disabled_shows_original_without_setup_hint(self):
        out = text(self.card(ORIGINAL, DISABLED))
        self.assertIn("Original streaming home: Apple TV", out)
        self.assertNotIn("TMDB_API_KEY", out)
        self.assertNotIn("Couldn't load", out)

    def test_card_serialises_for_dash(self):
        import json

        import plotly

        json.dumps(self.card(ORIGINAL, OK, GB).to_plotly_json(), cls=plotly.utils.PlotlyJSONEncoder)


if __name__ == "__main__":
    unittest.main()