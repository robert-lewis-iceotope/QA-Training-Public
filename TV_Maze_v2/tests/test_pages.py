"""Render every page and the server-side callbacks with TVmaze and TMDB stubbed (no network).

These are smoke tests (each page builds and serialises for Dash) plus checks of
behaviour that is easy to break: season selection, person facts, compare winners.
"""

import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import plotly
    from dash.development.base_component import Component

    import callbacks
    import views
    from client import TVMazeError, client
    from watch import tmdb
except ImportError as exc:  # dash not installed
    raise unittest.SkipTest(f"dash is needed for page tests: {exc}")

NOW = datetime.now(timezone.utc)


def stamp(days):
    return (NOW + timedelta(days=days)).isoformat()


def ep(season, number, days, rating=8.0):
    when = stamp(days)
    return {"id": season * 100 + number, "season": season, "number": number, "name": f"Ep {season}.{number}",
            "airstamp": when, "airdate": when[:10], "runtime": 50, "rating": {"average": rating if days < 0 else None}}


EPISODES = [ep(1, 1, -400, 8.0), ep(1, 2, -393, 9.1), ep(2, 1, -30, 7.2), ep(2, 2, 3)]
SHOW = {
    "id": 1, "name": "Alpha", "status": "Running", "premiered": "2020-01-01", "genres": ["Drama", "Thriller"],
    "rating": {"average": 8.4}, "network": {"name": "BBC One", "country": {"name": "United Kingdom"}, "officialSite": "https://bbc.co.uk"},
    "externals": {"imdb": "tt001"}, "averageRuntime": 50, "officialSite": "https://alpha.tv", "url": "https://www.tvmaze.com/shows/1",
    "schedule": {"days": ["Monday"], "time": "21:00"}, "image": {"medium": "m.jpg", "original": "o.jpg"},
    "_embedded": {
        "episodes": EPISODES,
        "seasons": [{"number": 1, "premiereDate": "2020-01-01", "endDate": "2020-02-01"}, {"number": 2, "premiereDate": "2021-01-01"}],
        "cast": [{"person": {"id": 10, "name": "Ann Actor"}, "character": {"name": "Hero"}, "voice": False}],
        "crew": [{"type": "Creator", "person": {"name": "Cee Creator"}}, {"type": "Writer", "person": {"name": "Wri Ter"}}],
        "images": [{"type": "background", "main": True, "resolutions": {"original": {"url": "bg.jpg", "width": 1920}}}],
        "akas": [{"name": "Alfa"}],
        "nextepisode": EPISODES[3], "previousepisode": EPISODES[2],
    },
}
OTHER = {**SHOW, "id": 2, "name": "Beta", "status": "Ended", "ended": "2022-01-01", "rating": {"average": 7.0}, "genres": ["Drama"],
         "_embedded": {**SHOW["_embedded"], "nextepisode": None, "episodes": EPISODES[:3]}}
SHOWS = {1: SHOW, 2: OTHER}
PERSON = {"id": 10, "name": "Ann Actor", "birthday": "1980-06-15", "deathday": None, "country": {"name": "United Kingdom"}}
CREDITS = [{"_embedded": {"show": SHOW}, "_links": {"character": {"name": "Hero"}}, "voice": False}]
SCHEDULE = [{"airstamp": stamp(0.1), "airtime": "21:00", "season": 2, "number": 2, "name": "Tonight", "show": SHOW}]
WATCHLIST = [{"id": 1, "name": "Alpha", "image": "m.jpg"}, {"id": 2, "name": "Beta", "image": None}]


def text(node):
    """All visible text in a component tree."""
    if isinstance(node, str):
        return node
    if isinstance(node, (list, tuple)):
        return " ".join(text(n) for n in node if n is not None)
    if isinstance(node, Component):
        return text(getattr(node, "children", None) or "")
    return ""


class PageTestCase(unittest.TestCase):
    def setUp(self):
        stubs = {
            "get_show": lambda sid, embeds=None: SHOWS.get(int(sid)),
            "get_show_summary": lambda sid: SHOWS.get(int(sid)),
            "get_person": lambda pid: PERSON if pid == 10 else None,
            "get_person_credits": lambda pid: CREDITS,
            "get_schedule": lambda country, day: SCHEDULE,
            "get_web_schedule": lambda day, country=None: SCHEDULE,
            "search_shows": lambda q: [{"score": 0.9, "show": SHOW}, {"score": 0.5, "show": OTHER}] if q != "none" else [],
            "lookup_imdb": lambda imdb: SHOW,
        }
        for name, fn in stubs.items():
            patcher = mock.patch.object(client, name, side_effect=fn)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(tmdb, "api_key", "")
        patcher.start()
        self.addCleanup(patcher.stop)

    def render(self, result):
        """Check a page result serialises for Dash and return (title, text)."""
        title, page = result
        json.dumps(page, cls=plotly.utils.PlotlyJSONEncoder)
        return title, text(page)


class PageTests(PageTestCase):
    def test_every_page_renders(self):
        pages = {
            "home": lambda: views.home_page(WATCHLIST, ["alpha"], WATCHLIST),
            "home_empty": lambda: views.home_page([], [], []),
            "search": lambda: views.search_page("alpha", WATCHLIST),
            "search_blank": lambda: views.search_page("", []),
            "search_none": lambda: views.search_page("none", []),
            "person": lambda: views.person_page(10, WATCHLIST),
            "tonight": lambda: views.tonight_page("GB", "tv", 0, WATCHLIST),
            "tonight_web": lambda: views.tonight_page("??", "web", 99, []),
            "watchlist": lambda: views.watchlist_page(WATCHLIST),
            "watchlist_empty": lambda: views.watchlist_page([]),
            "compare_pick": lambda: views.compare_page(1, None, WATCHLIST, []),
            "compare": lambda: views.compare_page(1, 2, WATCHLIST, []),
            "not_found": views.not_found_page,
            **{f"show_{tab}": (lambda tab=tab: views.show_page(1, tab, None, WATCHLIST)) for tab in ("overview", "episodes", "cast", "gallery")},
        }
        for name, build in pages.items():
            with self.subTest(page=name):
                title, _ = self.render(build())
                self.assertTrue(title)

    def test_show_overview_content(self):
        title, out = self.render(views.show_page(1, "overview", None, []))
        self.assertEqual(title, "Alpha")
        for part in ("Next episode", "Highest rated", "Binge calculator", "Top cast", "Also known as", "Alfa", "Broadcaster"):
            self.assertIn(part, out)

    def test_unknown_tab_falls_back_to_overview(self):
        self.assertIn("Binge calculator", self.render(views.show_page(1, "bogus", None, []))[1])

    def test_missing_show_and_person(self):
        self.assertEqual(self.render(views.show_page(99, "overview", None, []))[0], "Not found")
        self.assertEqual(self.render(views.person_page(99, []))[0], "Not found")

    def test_episodes_season_selection(self):
        # Running show: defaults to the season of the next episode.
        self.assertIn("Season 2", self.render(views.show_page(1, "episodes", None, []))[1])
        self.assertIn("Season 1", self.render(views.show_page(1, "episodes", "1", []))[1])
        for bad in ("x", "99", "-1"):
            self.assertIn("Season 2", self.render(views.show_page(1, "episodes", bad, []))[1])
        # Ended show: defaults to the first season.
        self.assertIn("Season 1", self.render(views.show_page(2, "episodes", None, []))[1])

    def test_all_episodes_view_has_no_season_dates(self):
        out = self.render(views.show_page(1, "episodes", "all", []))[1]
        self.assertIn("All episodes", out)
        self.assertIn("4 episodes", out)
        self.assertNotIn("01 Jan 2021", out)

    def test_person_facts(self):
        out = self.render(views.person_page(10, []))[1]
        self.assertIn("15 Jun 1980 (age", out)
        self.assertIn("1 shows on TVmaze", out)
        self.assertRegex(out, r"as\s+Hero")

    def test_person_died_without_birthday(self):
        with mock.patch.dict(PERSON, {"birthday": None, "deathday": "2001-02-03"}):
            out = self.render(views.person_page(10, []))[1]
        self.assertIn("03 Feb 2001", out)
        self.assertNotIn("aged", out)

    def test_watchlist_groups(self):
        out = self.render(views.watchlist_page(WATCHLIST))[1]
        self.assertIn("Airing this week", out)
        self.assertIn("No upcoming episodes", out)
        self.assertIn("2 shows · 1 airing this week", out)

    def test_compare_marks_shared_genres_and_winner(self):
        _, page = views.compare_page(1, 2, [], [])
        dumped = json.dumps(page, cls=plotly.utils.PlotlyJSONEncoder)
        self.assertIn("chip-shared", dumped)
        self.assertIn("cmp-cell is-win", dumped)

    def test_compare_results_skip_the_kept_show(self):
        cards = views.compare_results("alpha", 1)
        self.assertEqual([c.href for c in cards], ["/compare?a=1&b=2"])
        self.assertIn("No shows match", text(views.compare_results("none", None)))


class CallbackTests(PageTestCase):
    def test_binge_text(self):
        runtimes = [[1, 50], [1, 55], [2, 60]]
        out = text(callbacks.binge(1, 1, runtimes))
        self.assertIn("2 h 45 min", out)
        self.assertIn("across 3 episodes", out)
        self.assertIn("3 days", out)
        self.assertIn("at 1 hour a day", out)
        self.assertIn("watching non-stop", text(callbacks.binge(2, 24, runtimes)))
        self.assertIn("across 1 episodes", text(callbacks.binge(2, 24, runtimes)))
        self.assertIn("at 4 hours a day", text(callbacks.binge(None, 4, runtimes)))

    def test_sync_watch_buttons(self):
        ids = [{"id": 1, "variant": "compact"}, {"id": 5, "variant": "full"}]
        labels, classes, titles, count = callbacks.sync_watch_buttons(WATCHLIST, ids)
        self.assertEqual(classes, ["watch-btn is-watched compact", "watch-btn"])
        self.assertEqual(titles, ["Remove from watchlist", "Add to watchlist"])
        self.assertEqual(count, "2")
        self.assertEqual(callbacks.sync_watch_buttons([], [])[3], "")

    def test_where_to_watch_never_raises(self):
        with mock.patch.object(client, "get_show", side_effect=TVMazeError("down")):
            with self.assertLogs("callbacks", "ERROR"):
                self.assertIsNone(callbacks.where_to_watch(1))

    def test_compare_search(self):
        self.assertEqual(callbacks.compare_search("  ", None), [])
        self.assertEqual(len(callbacks.compare_search("alpha", None)), 2)
        with mock.patch.object(client, "search_shows", side_effect=TVMazeError("TVmaze is busy")):
            self.assertIn("busy", text(callbacks.compare_search("alpha", None)))


if __name__ == "__main__":
    unittest.main()
