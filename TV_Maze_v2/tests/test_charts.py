"""Tests for the charts: ranking helpers, the catalogue builder and the page (no network)."""

import json
import os
import sys
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import services as svc  # noqa: E402
from catalogue import BUILDING, EMPTY, READY, Catalogue, Snapshot  # noqa: E402
from client import TVMazeError  # noqa: E402

TODAY = date(2026, 12, 16)


def show(sid, rating, weight=99, genres=("Drama",), country="GB", streaming=False, status="Ended", premiered="2010-01-01", ended="2015-01-01", runtime=60):
    """An entry as catalogue_entry would store it."""
    channel = {"name": "Net", "country": {"code": country, "name": country}} if country else None
    return {"id": sid, "name": f"Show {sid}", "rating": {"average": rating}, "weight": weight, "genres": list(genres), "status": status,
            "premiered": premiered, "ended": ended, "averageRuntime": runtime, "network": channel, "streaming": streaming, "image": None, "summary": "S"}


class CatalogueEntryTests(unittest.TestCase):
    def test_trims_a_rated_show(self):
        raw = {"id": 1, "name": "A", "rating": {"average": 8.5}, "weight": 90, "genres": ["Drama", None], "status": "Running",
               "premiered": "2020-01-01", "averageRuntime": 45, "webChannel": {"name": "Netflix", "country": None},
               "image": {"medium": "m.jpg", "original": "o.jpg"}, "summary": "<p>" + "word " * 100 + "</p>", "_links": {}, "externals": {}}
        entry = svc.catalogue_entry(raw, summary_chars=30)
        self.assertEqual(entry["rating"], {"average": 8.5})
        self.assertEqual(entry["genres"], ["Drama"])
        self.assertTrue(entry["streaming"])
        self.assertEqual(entry["image"], {"medium": "m.jpg"})
        self.assertTrue(entry["summary"].endswith("…"))
        self.assertLessEqual(len(entry["summary"]), 31)
        self.assertNotIn("_links", entry)

    def test_unrated_shows_are_skipped(self):
        self.assertIsNone(svc.catalogue_entry({"id": 1, "rating": {"average": None}}))
        self.assertIsNone(svc.catalogue_entry({"rating": {"average": 7}}))


class RankingTests(unittest.TestCase):
    SHOWS = [
        show(1, 9.0, 100, ("Drama", "Crime")),
        show(2, 9.5, 50, ("Comedy",), country="US"),
        show(3, 8.6, 70, ("Comedy",), country=None, streaming=True),
        show(4, 8.0, 99, ("Science-Fiction",), status="Running", premiered="2025-02-01", ended=None),
        show(5, 9.2, 97, ("Drama",), premiered="2000-01-01", ended="2012-01-01"),
    ]

    def ids(self, *args, **kwargs):
        return [s["id"] for s in svc.rank_chart(self.SHOWS, *args, today=TODAY, **kwargs)]

    def test_top_needs_popularity_and_sorts_by_rating(self):
        self.assertEqual(self.ids("top"), [5, 1, 4])

    def test_popular_sorts_by_weight(self):
        self.assertEqual(self.ids("popular")[:2], [1, 4])

    def test_gems_are_rated_but_less_watched(self):
        self.assertEqual(self.ids("gems"), [3])

    def test_epic_and_fresh(self):
        self.assertEqual(self.ids("epic"), [5])
        self.assertEqual(self.ids("fresh"), [4])

    def test_filters(self):
        self.assertEqual(self.ids("popular", region="US"), [2])
        self.assertEqual(self.ids("popular", region=svc.CHART_STREAMING_REGION), [3])
        self.assertEqual(self.ids("top", category="Crime"), [1])
        self.assertEqual(self.ids("popular", category="laugh"), [3, 2])
        self.assertEqual(self.ids("top", category="mind"), [4])
        self.assertEqual(self.ids("top", status="Running"), [4])

    def test_chart_region(self):
        self.assertEqual(svc.chart_region(show(1, 8)), "GB")
        self.assertEqual(svc.chart_region(show(1, 8, country=None, streaming=True)), svc.CHART_STREAMING_REGION)
        self.assertEqual(svc.chart_region(show(1, 8, country=None)), "")

    def test_top_share_and_pitch(self):
        ratings = sorted([5.0, 6.0, 7.0, 8.0] * 25)
        self.assertEqual(svc.top_share(8.0, ratings), 0.25)
        self.assertIsNone(svc.top_share(None, ratings))
        best = show(1, 9.9, weight=100, status="Running", premiered="2010-01-01", ended=None, runtime=25)
        lines = svc.pitch_lines(best, 0.01, TODAY, limit=5)
        self.assertEqual(lines[0], "Top 1% of all rated shows")
        self.assertIn("A fan favourite", lines)
        self.assertIn("New episodes still coming", lines)
        self.assertIn("17 years on air", lines)
        self.assertIn("Bite-size episodes", lines)
        self.assertEqual(len(svc.pitch_lines(best, 0.01, TODAY)), 2)


class FakeIndex:
    """Stands in for TVMazeClient.get_show_index: ``pages`` lists, then None."""

    def __init__(self, pages, fail_at=None):
        self.pages, self.fail_at, self.calls = pages, fail_at, 0

    def get_show_index(self, page):
        self.calls += 1
        if page == self.fail_at:
            raise TVMazeError("TVmaze is busy")
        return self.pages[page] if page < len(self.pages) else None


RAW = [{"id": i, "name": f"S{i}", "rating": {"average": 7 + i / 10}, "weight": 90} for i in range(1, 4)] + [{"id": 9, "rating": {"average": None}}]


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "catalogue.json"

    def make(self, api, **kwargs):
        return Catalogue(api, self.path, publish_every=1, estimated_pages=2, **kwargs)

    def test_builds_saves_and_reloads(self):
        cat = self.make(FakeIndex([RAW[:2], RAW[2:]]))
        cat._build()
        snap = cat.snapshot()
        self.assertEqual(snap.status, READY)
        self.assertEqual([s["id"] for s in snap.shows], [1, 2, 3])
        self.assertEqual(snap.sorted_ratings, [7.1, 7.2, 7.3])
        self.assertEqual(len(json.loads(self.path.read_text(encoding="utf-8"))["shows"]), 3)

        fresh = self.make(FakeIndex([]))
        with mock.patch("catalogue.threading.Thread") as thread:
            fresh.ensure_started()
        thread.assert_not_called()  # loaded from disk and not stale
        self.assertEqual(fresh.snapshot().status, READY)
        self.assertEqual(len(fresh.snapshot().shows), 3)

    def test_publishes_partial_results_while_building(self):
        cat = self.make(FakeIndex([RAW[:2], RAW[2:]]))
        seen = []
        original = cat._publish
        cat._publish = lambda shows, pages: (original(shows, pages), seen.append(cat.snapshot()))
        cat._build()
        self.assertEqual(seen[0].status, BUILDING)
        self.assertEqual(len(seen[0].shows), 2)
        self.assertGreater(seen[0].progress, 0)

    def test_failure_keeps_partial_results_and_does_not_save(self):
        cat = self.make(FakeIndex([RAW[:2], RAW[2:]], fail_at=1))
        cat._build()
        snap = cat.snapshot()
        self.assertEqual(snap.status, READY)
        self.assertEqual(len(snap.shows), 2)
        self.assertEqual(snap.error, "TVmaze is busy")
        self.assertFalse(self.path.exists())

    def test_failure_with_nothing_is_empty(self):
        cat = self.make(FakeIndex([], fail_at=0))
        cat._build()
        self.assertEqual(cat.snapshot().status, EMPTY)

    def test_stale_file_is_shown_and_rebuilt(self):
        self.path.write_text(json.dumps({"shows": [show(1, 8)]}), encoding="utf-8")
        old = time.time() - 30 * 86400
        os.utime(self.path, (old, old))
        cat = self.make(FakeIndex([]), max_age_days=7)
        with mock.patch("catalogue.threading.Thread") as thread:
            cat.ensure_started()
            cat.ensure_started()  # second call doesn't start another build
        self.assertEqual(thread.call_count, 1)
        self.assertEqual(cat.snapshot().status, READY)

    def test_corrupt_file_starts_a_build(self):
        self.path.write_text("{not json", encoding="utf-8")
        cat = self.make(FakeIndex([]))
        with mock.patch("catalogue.threading.Thread") as thread:
            cat.ensure_started()
        thread.assert_called_once()
        self.assertEqual(cat.snapshot().status, BUILDING)


try:
    import plotly
    from dash.development.base_component import Component

    import callbacks
    import views
    from views import rankings as charts_view
except ImportError:  # dash not installed
    charts_view = None


def text(node):
    if isinstance(node, str):
        return node
    if isinstance(node, (list, tuple)):
        return " ".join(text(n) for n in node if n is not None)
    if isinstance(node, Component):
        return text(getattr(node, "children", None) or "")
    return ""


@unittest.skipIf(charts_view is None, "dash is needed for page tests")
class ChartsPageTests(unittest.TestCase):
    SHOWS = [show(i, 9.5 - i / 10, weight=99, genres=("Comedy",) if i % 2 else ("Drama",)) for i in range(1, 31)]

    def use(self, snap):
        for target in ("views.rankings.catalogue", "callbacks.catalogue"):
            patcher = mock.patch(target)
            fake = patcher.start()
            fake.snapshot.return_value = snap
            self.addCleanup(patcher.stop)

    def page(self, **params):
        title, page = views.charts_page(charts_view.clean_params(**{"sort": None, "region": None, "category": None, "status": None, "limit": None, **params}), [])
        json.dumps(page, cls=plotly.utils.PlotlyJSONEncoder)
        return title, page, text(page)

    def test_clean_params_and_href(self):
        p = charts_view.clean_params("bogus", "ZZ", "", "Maybe", 999)
        self.assertEqual(p, {"sort": "top", "region": "", "cat": "", "status": "", "n": 60})
        self.assertEqual(charts_view.href(p), "/charts")
        self.assertEqual(charts_view.href(p, sort="gems", region="GB"), "/charts?sort=gems&region=GB")
        self.assertEqual(charts_view.href(p, n=24), "/charts?n=24")

    def test_ready_page_has_podium_list_and_more(self):
        self.use(Snapshot(READY, self.SHOWS, sorted(s["rating"]["average"] for s in self.SHOWS)))
        title, page, out = self.page()
        self.assertEqual(title, "Charts · Top rated")
        for part in ("What should I watch next?", "Surprise me", "Show 1", "Show 12", "Show more", "Edge of your seat", "Top 10% of all rated shows"):
            self.assertIn(part, out)
        self.assertNotIn("Show 13", out)
        dumped = json.dumps(page, cls=plotly.utils.PlotlyJSONEncoder)
        self.assertIn("podium-1", dumped)
        self.assertEqual(dumped.count('"type": "chart-eps"'), 12)

    def test_category_filter_and_empty_result(self):
        self.use(Snapshot(READY, self.SHOWS, []))
        out = self.page(category="Comedy")[2]
        self.assertIn("Show 1", out)
        self.assertNotIn("Show 2 ", out + " ")
        self.assertIn("Nothing matches", self.page(region="JP")[2])

    def test_building_page_shows_progress_and_polls(self):
        self.use(Snapshot(BUILDING, self.SHOWS[:5], [], progress=0.4))
        _, page, out = self.page()
        self.assertIn("40% done", out)
        dumped = json.dumps(page, cls=plotly.utils.PlotlyJSONEncoder)
        self.assertIn('"disabled": false', dumped)

    def test_empty_catalogue(self):
        self.use(Snapshot(EMPTY, error="Can't reach TVmaze."))
        self.assertIn("Can't reach TVmaze.", self.page()[2])

    def test_refresh_stops_when_ready(self):
        self.use(Snapshot(READY, self.SHOWS, []))
        body, disabled = callbacks.refresh_charts(1, charts_view.clean_params(None, None, None, None, None), [])
        self.assertTrue(disabled)
        self.assertIn("Show 1", text(body))

    def test_episode_counts(self):
        with mock.patch.object(callbacks.client, "get_episode_count", side_effect=lambda sid: {1: 10, 2: 0}[sid]):
            out = callbacks.chart_episodes([[1, 60], [2, 30]], [{"id": 2}, {"id": 1}])
        self.assertEqual(out, ["", "10 episodes · 10 h to binge"])
        with mock.patch.object(callbacks.client, "get_episode_count", side_effect=TVMazeError("down")):
            self.assertEqual(callbacks.chart_episodes([[1, 60]], [{"id": 1}]), [""])


if __name__ == "__main__":
    unittest.main()
