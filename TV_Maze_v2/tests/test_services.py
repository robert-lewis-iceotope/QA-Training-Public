"""Unit tests for the pure helpers in services.py. Run: python -m unittest discover TV_Maze_v2/tests"""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import services as svc  # noqa: E402

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def ep(season, number, rating=None, airstamp="2020-01-01T21:00:00+00:00", runtime=60, name="Ep"):
    return {"id": season * 100 + number, "season": season, "number": number, "name": name,
            "rating": {"average": rating}, "airstamp": airstamp, "airdate": airstamp[:10] if airstamp else None, "runtime": runtime}


SHOW = {
    "id": 1, "name": "Test Show", "status": "Ended", "premiered": "2018-03-01", "ended": "2020-06-01",
    "network": {"name": "BBC One", "country": {"name": "United Kingdom"}},
    "schedule": {"days": ["Tuesday"], "time": "21:00"}, "rating": {"average": 8.1}, "genres": ["Drama"],
    "_embedded": {
        "episodes": [ep(1, 1, 8.0), ep(1, 2, 9.0), ep(2, 1, 7.0)],
        "seasons": [{"number": 1}, {"number": 2}],
        "cast": [{"person": {"name": "A. Actor"}, "character": {"name": "Hero"}}],
    },
}


class TextTests(unittest.TestCase):
    def test_clean_html_strips_tags_and_whitespace(self):
        self.assertEqual(svc.clean_html("<p>Hello <b>world</b>\n  again</p>"), "Hello world again")
        self.assertEqual(svc.clean_html(None), "")

    def test_initials(self):
        self.assertEqual(svc.initials("breaking bad"), "BB")
        self.assertEqual(svc.initials(""), "?")

    def test_parse_imdb_id(self):
        self.assertEqual(svc.parse_imdb_id("https://www.imdb.com/title/tt0903747/"), "tt0903747")
        self.assertEqual(svc.parse_imdb_id("TT0903747"), "tt0903747")
        self.assertIsNone(svc.parse_imdb_id("breaking bad"))


class TimeTests(unittest.TestCase):
    def test_humanize_delta(self):
        self.assertEqual(svc.humanize_delta(NOW + timedelta(days=2, hours=3), NOW), "in 2d 3h")
        self.assertEqual(svc.humanize_delta(NOW + timedelta(minutes=45), NOW), "in 45m")
        self.assertEqual(svc.humanize_delta(NOW - timedelta(hours=5, minutes=2), NOW), "5h 2m ago")
        self.assertEqual(svc.humanize_delta(NOW + timedelta(seconds=10), NOW), "airing now")
        self.assertEqual(svc.humanize_delta(None, NOW), "Date TBA")
        self.assertEqual(svc.humanize_delta(NOW - timedelta(days=2600), NOW), "7 years ago")
        self.assertEqual(svc.humanize_delta(NOW + timedelta(days=90), NOW), "in 3 months")

    def test_year_range(self):
        self.assertEqual(svc.year_range(SHOW), "2018 – 2020")
        self.assertEqual(svc.year_range({"premiered": "2019-01-01", "status": "Running"}), "2019 – present")
        self.assertEqual(svc.year_range({}), "TBA")

    def test_format_duration(self):
        self.assertEqual(svc.format_duration(45), "45 min")
        self.assertEqual(svc.format_duration(320), "5 h 20 min")
        self.assertEqual(svc.format_duration(3720), "62 h")
        self.assertEqual(svc.format_duration(0), "—")

    def test_is_aired_uses_airdate_when_no_airstamp(self):
        self.assertTrue(svc.is_aired({"airdate": "2020-01-01"}, NOW))
        self.assertFalse(svc.is_aired({"airdate": "2030-01-01"}, NOW))
        self.assertFalse(svc.is_aired({}, NOW))


class ShowTests(unittest.TestCase):
    def test_schedule_text(self):
        self.assertEqual(svc.schedule_text(SHOW), "Tuesdays at 21:00")
        weekdays = {"schedule": {"days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"], "time": "18:00"}}
        self.assertEqual(svc.schedule_text(weekdays), "Weekdays at 18:00")
        self.assertEqual(svc.schedule_text({"webChannel": {"name": "Netflix"}}), "Streaming")

    def test_network_fallbacks(self):
        self.assertEqual(svc.network_name({}), "Unknown network")
        self.assertEqual(svc.network_name({"webChannel": {"name": "Netflix"}}), "Netflix")
        self.assertEqual(svc.network_country({"webChannel": {"name": "Netflix", "country": None}}), "Worldwide")

    def test_rating_tier(self):
        self.assertEqual(svc.rating_tier(9.0), "great")
        self.assertEqual(svc.rating_tier(7.9), "good")
        self.assertEqual(svc.rating_tier(6.9), "mixed")
        self.assertEqual(svc.rating_tier(5.0), "poor")
        self.assertEqual(svc.rating_tier(None), "none")

    def test_show_stats(self):
        stats = svc.show_stats(SHOW, NOW)
        self.assertEqual(stats["seasons"], 2)
        self.assertEqual(stats["episodes"], 3)
        self.assertEqual(stats["minutes"], 180)
        self.assertEqual(stats["avg_episode_rating"], 8.0)
        self.assertEqual(stats["best"]["number"], 2)
        self.assertEqual(stats["worst"]["season"], 2)
        self.assertEqual(stats["years"], 3)

    def test_show_stats_ignores_unaired(self):
        show = {"_embedded": {"episodes": [ep(1, 1, 8.0), ep(1, 2, None, "2030-01-01T21:00:00+00:00")]}}
        stats = svc.show_stats(show, NOW)
        self.assertEqual(stats["aired"], 1)
        self.assertEqual(stats["minutes"], 60)

    def test_headline_episode_for_ended_show_is_final(self):
        show = dict(SHOW, _embedded={"previousepisode": ep(2, 1)})
        label, episode = svc.headline_episode(show)
        self.assertEqual(label, "Final episode")
        self.assertEqual(episode["season"], 2)

    def test_headline_prefers_next_episode(self):
        show = {"status": "Running", "_embedded": {"nextepisode": ep(3, 1), "previousepisode": ep(2, 8)}}
        self.assertEqual(svc.headline_episode(show)[0], "Next episode")

    def test_pick_image_prefers_main(self):
        images = [
            {"type": "background", "main": False, "resolutions": {"original": {"url": "a", "width": 3000}}},
            {"type": "background", "main": True, "resolutions": {"original": {"url": "b", "width": 1000}}},
            {"type": "poster", "main": True, "resolutions": {"original": {"url": "c"}}},
        ]
        self.assertEqual(svc.pick_image(images, "background"), "b")
        self.assertIsNone(svc.pick_image(images, "banner"))

    def test_binge_helpers(self):
        pairs = [(1, 60), (1, 60), (2, 45)]
        self.assertEqual(svc.binge_minutes(pairs), 165)
        self.assertEqual(svc.binge_minutes(pairs, from_season=2), 45)
        self.assertEqual(svc.days_to_finish(165, 2), 2)
        self.assertEqual(svc.days_to_finish(0, 2), 0)

    def test_popular_shows_dedupes_and_ranks_by_weight(self):
        raw = [
            {"airstamp": "2026-01-01T20:00:00+00:00", "show": {"id": 1, "weight": 10}},
            {"airstamp": "2026-01-01T21:00:00+00:00", "show": {"id": 2, "weight": 90}},
            {"airstamp": "2026-01-01T22:00:00+00:00", "show": {"id": 1, "weight": 10}},
            {"airstamp": "2026-01-01T22:00:00+00:00", "_embedded": {"show": {"id": 3, "weight": 50}}},
        ]
        entries = svc.schedule_entries(raw)
        self.assertEqual(len(entries), 4)
        self.assertEqual([s["id"] for s in svc.popular_shows(entries)], [2, 3, 1])


class HelperTests(unittest.TestCase):
    def test_age_on(self):
        born = datetime(1980, 6, 15).date()
        self.assertEqual(svc.age_on(born, datetime(2020, 6, 14).date()), 39)
        self.assertEqual(svc.age_on(born, datetime(2020, 6, 15).date()), 40)

    def test_show_runtime_prefers_average(self):
        self.assertEqual(svc.show_runtime({"averageRuntime": 42, "runtime": 60}), 42)
        self.assertEqual(svc.show_runtime({"runtime": 60}), 60)
        self.assertIsNone(svc.show_runtime({}))
        self.assertEqual(svc.episode_runtime({}, {"runtime": 30}), 30)
        self.assertEqual(svc.episode_runtime({}), 0)

    def test_upcoming_episodes(self):
        future = ep(3, 1, airstamp="2030-01-01T21:00:00+00:00")
        show = {"_embedded": {"episodes": [ep(1, 1), future]}}
        self.assertEqual(svc.upcoming_episodes(show, NOW), [future])
        self.assertEqual(svc.upcoming_episodes({}, NOW), [])

    def test_next_air_time(self):
        show = {"_embedded": {"nextepisode": ep(3, 1, airstamp="2030-01-01T21:00:00+00:00")}}
        self.assertEqual(svc.next_air_time(show).year, 2030)
        self.assertEqual(svc.next_air_time({}), svc.FAR_FUTURE)

    def test_watchlist_records(self):
        show = {"id": 7, "name": "Seven", "image": {"medium": "m.jpg", "original": "o.jpg"}}
        entry = svc.watch_entry(show)
        self.assertEqual(entry, {"id": 7, "name": "Seven", "image": "m.jpg"})
        self.assertEqual(svc.stored_show(entry), {"id": 7, "name": "Seven", "image": {"medium": "m.jpg"}})
        self.assertIsNone(svc.stored_show({"id": 8, "name": "Eight"})["image"])
        self.assertEqual(svc.watched_ids([entry, {"id": "9"}, {"name": "no id"}]), {7, 9})
        self.assertEqual(svc.watched_ids(None), set())

    def test_remember_moves_to_front_and_limits(self):
        self.assertEqual(svc.remember(["a", "B", "c"], "b", 3), ["b", "a", "c"])
        self.assertEqual(svc.remember(["a", "b", "c"], "d", 3), ["d", "a", "b"])
        items = [{"id": 1}, {"id": 2}]
        self.assertEqual(svc.remember(items, {"id": 2}, 5, key=lambda i: i["id"]), [{"id": 2}, {"id": 1}])


class ExportTests(unittest.TestCase):
    def test_episodes_csv(self):
        text = svc.episodes_csv(SHOW)
        lines = text.strip().splitlines()
        self.assertEqual(len(lines), 4)
        self.assertIn("S01E02", lines[2])

    def test_profile_markdown(self):
        md = svc.profile_markdown(SHOW)
        self.assertTrue(md.startswith("# Test Show"))
        self.assertIn("A. Actor as Hero", md)
        self.assertIn("TVmaze", md)

    def test_build_ics(self):
        ics = svc.build_ics([(SHOW, ep(3, 1, airstamp="2027-01-05T21:00:00+00:00", name="New, part; one"))], NOW)
        self.assertIn("BEGIN:VEVENT", ics)
        self.assertIn("DTSTART:20270105T210000Z", ics)
        self.assertIn("DTEND:20270105T220000Z", ics)
        self.assertIn("New\\, part\\; one", ics)
        self.assertTrue(ics.endswith("END:VCALENDAR\r\n"))

    def test_build_ics_skips_episodes_without_airstamp(self):
        ics = svc.build_ics([(SHOW, {"name": "TBA"})], NOW)
        self.assertNotIn("BEGIN:VEVENT", ics)


class WhereToWatchTests(unittest.TestCase):
    PROVIDERS = {
        "link": "https://www.themoviedb.org/tv/1/watch?locale=GB",
        "flatrate": [
            {"provider_id": 2, "provider_name": "Second", "display_priority": 5, "logo_path": "/b.jpg"},
            {"provider_id": 1, "provider_name": "First", "display_priority": 1, "logo_path": "/a.jpg"},
            {"provider_id": 6, "provider_name": "No priority", "display_priority": None},
        ],
        "free": [{"provider_id": 3, "provider_name": "Free TV", "display_priority": 1}],
        "ads": [
            {"provider_id": 3, "provider_name": "Free TV", "display_priority": 1},
            {"provider_id": 4, "provider_name": "Ad TV", "display_priority": 2},
        ],
        "buy": [{"provider_id": 5, "provider_name": "Shop", "display_priority": 1}],
    }

    def test_groups_in_order_sorted_and_deduplicated(self):
        watch = svc.where_to_watch(SHOW, "ok", self.PROVIDERS, logo_root="https://img")
        self.assertEqual([label for label, _ in watch["groups"]], ["Stream", "Free", "Buy"])
        stream = watch["groups"][0][1]
        self.assertEqual([p["name"] for p in stream], ["First", "Second", "No priority"])
        self.assertEqual(stream[0]["logo"], "https://img/a.jpg")
        self.assertEqual([p["name"] for p in watch["groups"][1][1]], ["Free TV", "Ad TV"])
        self.assertIsNone(watch["groups"][1][1][0]["logo"])
        self.assertEqual(watch["status"], "ok")
        self.assertEqual(watch["link"], self.PROVIDERS["link"])

    def test_nothing_to_show(self):
        watch = svc.where_to_watch(SHOW, "unavailable", None)
        self.assertEqual(watch, {"status": "unavailable", "groups": [], "link": None, "original": None})

    def test_malformed_providers_are_skipped(self):
        bad = {"link": "javascript:alert(1)", "flatrate": [None, "x", {"provider_name": ""}, {"provider_name": "Ok"}], "rent": {"a": 1}, "buy": "nope"}
        watch = svc.where_to_watch(SHOW, "ok", bad)
        self.assertEqual([(label, [p["name"] for p in items]) for label, items in watch["groups"]], [("Stream", ["Ok"])])
        self.assertIsNone(watch["link"])
        self.assertEqual(svc.where_to_watch(SHOW, "ok", "x")["groups"], [])

    def test_original_comes_from_web_channel(self):
        show = {**SHOW, "network": None, "webChannel": {"name": "Apple TV", "officialSite": "https://tv.apple.com/", "country": None}}
        original = svc.where_to_watch(show, "disabled", {})["original"]
        self.assertEqual(original, {"name": "Apple TV", "url": "https://tv.apple.com/", "country": None})
        hulu = {**SHOW, "webChannel": {"name": "Hulu", "country": {"name": "United States"}}}
        self.assertEqual(svc.where_to_watch(hulu, "disabled", {})["original"]["country"], "United States")


if __name__ == "__main__":
    unittest.main()
