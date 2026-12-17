"""Tests for cricscores.parser.parse_scoreboard, using real saved ESPN responses."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timezone

from cricscores.models import Innings, MatchState
from cricscores.parser import parse_scoreboard
from tests.helpers import load_fixture


def event(**overrides):
    """A minimal scoreboard event, with fields replaced or removed (value None) as given."""
    base = {
        "id": "1",
        "name": "South Africa v England",
        "competitions": [{
            "date": "2026-12-17T08:00Z",
            "description": "1st Test",
            "class": {"generalClassCard": "Test"},
            "status": {"summary": "England won toss & batted",
                       "type": {"state": "in", "description": "Lunch"}},
            "competitors": [
                {"score": "", "team": {"displayName": "South Africa", "abbreviation": "SA"}},
                {"score": "136/0 (28 ov)", "team": {"displayName": "England", "abbreviation": "ENG"}},
            ],
        }],
    }
    for key, value in overrides.items():
        if value is None:
            base.pop(key, None)
        else:
            base[key] = value
    return base


class SouthAfricaEnglandTests(unittest.TestCase):
    """The 1st Test at lunch on day 1: England batting, South Africa yet to bat."""

    def setUp(self):
        self.board = parse_scoreboard(load_fixture("scoreboard_24198_test_match.json"), "24198")
        self.match = self.board.matches[0]

    def test_league(self):
        self.assertEqual(self.board.league_id, "24198")
        self.assertEqual(self.board.league_name, "England tour of South Africa 2026/27")
        self.assertEqual(len(self.board.matches), 1)

    def test_match_facts(self):
        m = self.match
        self.assertEqual((m.id, m.league_id, m.name), ("1525671", "24198", "South Africa v England"))
        self.assertEqual((m.description, m.match_format), ("1st Test", "Test"))
        self.assertEqual(m.start, datetime(2026, 12, 17, 8, 0, tzinfo=timezone.utc))
        self.assertEqual(m.state, MatchState.IN_PROGRESS)
        self.assertEqual(m.status_text, "Lunch")
        self.assertEqual(m.summary, "England won toss & batted")

    def test_teams_and_score_text(self):
        scores = [(t.name, t.abbreviation, t.score_text) for t in self.match.teams]
        self.assertIn(("South Africa", "SA", ""), scores)
        self.assertIn(("England", "ENG", "136/0 (28 ov)"), scores)


class Part3ExtractionTests(unittest.TestCase):
    """Innings, winner, venue, session and team order (Part 3)."""

    def setUp(self):
        self.sa_eng = parse_scoreboard(load_fixture("scoreboard_24198_test_match.json"), "24198")
        self.first_class = parse_scoreboard(load_fixture("scoreboard_8828_first_class.json"), "8828")

    def match(self, name):
        return next(m for m in self.first_class.matches if m.name == name)

    def test_only_batting_rows_are_a_teams_innings(self):
        south_africa, england = self.sa_eng.matches[0].teams
        # South Africa's linescore is a row of zeros for the 28 overs they fielded.
        self.assertEqual(south_africa.innings, ())
        self.assertEqual(england.innings, (Innings(number=1, runs=136, wickets=0, overs=28.0),))

    def test_four_innings_match(self):
        canterbury, wellington = self.match("Canterbury v Wellington").teams
        self.assertEqual([(i.number, i.runs, i.wickets, i.overs) for i in canterbury.innings],
                         [(2, 303, 10, 102.3), (4, 72, 1, 17.4)])
        self.assertEqual([(i.number, i.runs, i.all_out) for i in wellington.innings],
                         [(1, 235, True), (3, 139, True)])
        self.assertEqual(canterbury.innings[1].description, "target reached")

    def test_winner_is_read_from_the_string_flag(self):
        canterbury, wellington = self.match("Canterbury v Wellington").teams
        self.assertEqual((canterbury.winner, wellington.winner), (True, False))
        self.assertFalse(any(t.winner for t in self.sa_eng.matches[0].teams))

    def test_venue_and_session(self):
        m = self.sa_eng.matches[0]
        self.assertEqual((m.venue, m.session), ("The Wanderers Stadium, Johannesburg", "Day 1"))
        self.assertEqual(self.match("Canterbury v Wellington").session, "")  # null once finished

    def test_match_days_from_the_league_calendar(self):
        days = self.sa_eng.match_days
        self.assertEqual(days[0], date(2026, 12, 9))
        self.assertIn(date(2026, 12, 17), days)
        self.assertIn(date(2026, 12, 26), days)

    def test_home_side_is_put_first(self):
        e = event()
        competitors = e["competitions"][0]["competitors"]
        competitors[0]["homeAway"], competitors[1]["homeAway"] = "home", "away"
        competitors.reverse()  # ESPN lists England (away) first
        teams = parse_scoreboard({"events": [e]}, "1").matches[0].teams
        self.assertEqual([t.name for t in teams], ["South Africa", "England"])

    def test_order_is_kept_without_home_away(self):
        teams = parse_scoreboard({"events": [event()]}, "1").matches[0].teams
        self.assertEqual([t.name for t in teams], ["South Africa", "England"])

    def test_innings_values_are_read_defensively(self):
        e = event()
        e["competitions"][0]["competitors"][1]["linescores"] = [
            {"period": "1", "runs": "136", "wickets": None, "overs": "28.0", "isBatting": "true"},
            {"period": 2, "runs": "lots", "isBatting": True},
            "not a row",
            {"period": 3, "runs": 50, "isBatting": False},
        ]
        innings = parse_scoreboard({"events": [e]}, "1").matches[0].teams[1].innings
        self.assertEqual(innings, (Innings(1, 136, 0, 28.0), Innings(2, 0, 0, 0.0)))


class OtherCompetitionTests(unittest.TestCase):
    def test_first_class_results_and_live_match(self):
        board = parse_scoreboard(load_fixture("scoreboard_8828_first_class.json"), "8828")
        states = {m.name: m.state for m in board.matches}
        self.assertEqual(states["Central Districts v Auckland"], MatchState.IN_PROGRESS)
        self.assertEqual(states["Canterbury v Wellington"], MatchState.COMPLETED)
        result = next(m for m in board.matches if m.name == "Canterbury v Wellington")
        self.assertEqual(result.summary, "Canterbury won by 9 wkts")

    def test_start_time_with_seconds(self):
        board = parse_scoreboard({"events": [event(competitions=[{"date": "2026-12-14T21:30:00Z"}])]}, "1")
        self.assertEqual(board.matches[0].start, datetime(2026, 12, 14, 21, 30, tzinfo=timezone.utc))

    def test_off_season_empty_event_gives_no_matches(self):
        board = parse_scoreboard(load_fixture("scoreboard_8048_off_season.json"), "8048")
        self.assertEqual(board.league_name, "Indian Premier League")
        self.assertEqual(board.matches, ())


class DefensiveReadingTests(unittest.TestCase):
    def test_empty_response(self):
        board = parse_scoreboard({}, "24198")
        self.assertEqual((board.league_name, board.matches), ("League 24198", ()))

    def test_text_fields_have_spaces_collapsed(self):
        e = event()
        e["competitions"][0]["status"]["session"] = "Day 1  Session 2"
        e["competitions"][0]["status"]["summary"] = " England won toss &  batted "
        m = parse_scoreboard({"events": [e]}, "1").matches[0]
        self.assertEqual((m.session, m.summary), ("Day 1 Session 2", "England won toss & batted"))

    def test_unknown_state_is_not_an_error(self):
        e = event()
        e["competitions"][0]["status"]["type"]["state"] = "postponed"
        self.assertEqual(parse_scoreboard({"events": [e]}, "1").matches[0].state, MatchState.UNKNOWN)

    def test_missing_optional_fields_use_fallbacks(self):
        e = event(name=None)
        comp = e["competitions"][0]
        del comp["description"], comp["class"], comp["status"]
        comp["competitors"][1].pop("score")
        m = parse_scoreboard({"events": [e]}, "1").matches[0]
        self.assertEqual(m.name, "South Africa v England")  # built from the team names
        self.assertEqual((m.description, m.match_format, m.status_text, m.summary), ("", "", "", ""))
        self.assertEqual(m.teams[1].score_text, "")

    def test_unreadable_match_is_skipped_with_a_warning(self):
        bad_date = event(id="2", competitions=[{"date": "next Tuesday"}])
        no_id = event(id=None)
        wrong_shape = event(id="4", competitions=[{"competitors": "not a list of teams"}])
        with self.assertLogs("cricscores.parser", "WARNING") as logs:
            board = parse_scoreboard({"events": [event(), bad_date, no_id, wrong_shape]}, "1")
        self.assertEqual([m.id for m in board.matches], ["1"])
        self.assertEqual(len(logs.output), 3)
        self.assertIn("Skipped match 2", logs.output[0])


if __name__ == "__main__":
    unittest.main()
