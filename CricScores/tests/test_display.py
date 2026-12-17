"""Tests for readable output: report.format_match and friends, the text report,
and cricket_monitor's console display and full run."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

import cricket_monitor
from cricscores import report
from cricscores.models import Innings, Match, MatchState, TeamScore
from cricscores.parser import parse_scoreboard
from tests.helpers import load_fixture

SA_ENG_DISPLAY = """\
South Africa v England (1st Test, The Wanderers Stadium, Johannesburg, started 17 Dec 2026 08:00)
South Africa (yet to bat) v England 136/0 (28 ov)
Status: Lunch (Day 1)
England won toss & batted"""


def board(fixture: str, league_id: str):
    return parse_scoreboard(load_fixture(fixture), league_id)


def sa_eng() -> Match:
    return board("scoreboard_24198_test_match.json", "24198").matches[0]


def named(fixture: str, league_id: str, name: str) -> Match:
    return next(m for m in board(fixture, league_id).matches if m.name == name)


class FormatInningsTests(unittest.TestCase):
    def test_overs_in_cricket_notation(self):
        self.assertEqual([report.format_overs(o) for o in (28.0, 17.4, 0.1, 102.3, 50)],
                         ["28", "17.4", "0.1", "102.3", "50"])

    def test_innings_in_progress_all_out_and_declared(self):
        self.assertEqual(report.format_innings(Innings(1, 325, 7, 50.0)), "325/7 (50 ov)")
        self.assertEqual(report.format_innings(Innings(1, 303, 10, 102.3, "all out")), "303 (102.3 ov)")
        self.assertEqual(report.format_innings(Innings(1, 98, 9, 30.2, "all out")), "98 (30.2 ov)")  # one retired hurt
        self.assertEqual(report.format_innings(Innings(1, 450, 8, 130.0, "declared")), "450/8d (130 ov)")

    def test_team_without_innings(self):
        team = TeamScore("South Africa", "SA")
        self.assertEqual(report.format_team(team), "South Africa (yet to bat)")
        self.assertEqual(report.format_team(team, MatchState.COMPLETED), "South Africa (did not bat)")
        self.assertEqual(report.format_team(TeamScore("England", "ENG", score_text="136/0 (28 ov)")),
                         "England 136/0 (28 ov)", "falls back to ESPN's text when there are no innings")


class FormatMatchTests(unittest.TestCase):
    def test_live_test_match(self):
        self.assertEqual(report.format_match(sa_eng()), SA_ENG_DISPLAY)

    def test_times_follow_the_given_zone(self):
        first_line = report.format_match(sa_eng(), ZoneInfo("Africa/Johannesburg")).splitlines()[0]
        self.assertTrue(first_line.endswith("started 17 Dec 2026 10:00)"), first_line)

    def test_four_innings_result(self):
        match = named("scoreboard_8828_first_class.json", "8828", "Canterbury v Wellington")
        self.assertEqual(report.format_match(match).splitlines()[1:], [
            "Canterbury 303 (102.3 ov) & 72/1 (17.4 ov) v Wellington 235 (70.2 ov) & 139 (58.1 ov)",
            "Status: Result",
            "Canterbury won by 9 wkts",
        ])

    def test_t20_chase(self):
        match = named("scoreboard_8044_t20_live.json", "8044", "Hobart Hurricanes v Brisbane Heat")
        self.assertEqual(report.format_match(match).splitlines()[1:], [
            "Hobart Hurricanes 157/8 (20 ov) v Brisbane Heat 4/0 (1 ov)",
            "Status: Live",
            "Heat require 154 runs",
        ])

    def test_scheduled_match_has_no_score_line(self):
        fixture = Match(id="1", league_id="24198", name="South Africa v England", description="2nd Test",
                        match_format="Test", start=datetime(2026, 12, 26, 8, 0, tzinfo=timezone.utc),
                        state=MatchState.SCHEDULED, status_text="Scheduled", venue="Kingsmead, Durban",
                        teams=(TeamScore("South Africa", "SA"), TeamScore("England", "ENG")))
        self.assertEqual(
            report.format_match(fixture, ZoneInfo("Africa/Johannesburg")),
            "South Africa v England (2nd Test, Kingsmead, Durban, starts 26 Dec 2026 10:00)\nStatus: Scheduled",
        )

    def test_match_with_missing_details(self):
        bare = Match(id="1", league_id="1", name="A v B", description="", match_format="",
                     start=datetime(2026, 12, 17, tzinfo=timezone.utc), state=MatchState.UNKNOWN, status_text="")
        self.assertEqual(report.format_match(bare), "A v B (started 17 Dec 2026 00:00)\nStatus: Unknown")


class ZoneLabelTests(unittest.TestCase):
    def test_short_names_are_kept_and_long_ones_become_offsets(self):
        when = datetime(2026, 12, 17, 10, 25)
        self.assertEqual(report.zone_label(when.replace(tzinfo=ZoneInfo("Europe/London"))), "GMT")
        self.assertEqual(report.zone_label(when.replace(tzinfo=ZoneInfo("Africa/Johannesburg"))), "SAST")
        windows_style = timezone(timedelta(hours=5, minutes=30), "India Standard Time")
        self.assertEqual(report.zone_label(when.replace(tzinfo=windows_style)), "UTC+05:30")
        self.assertEqual(report.zone_label(when.replace(tzinfo=timezone(timedelta(hours=-3), "x y"))), "UTC-03:00")


class TextReportTests(unittest.TestCase):
    LONDON_1025 = datetime(2026, 12, 17, 10, 25, tzinfo=ZoneInfo("Europe/London"))

    def info(self, **changes) -> report.ReportInfo:
        values = dict(league_id="24198", league_name="England tour of South Africa 2026/27",
                      generated_at=self.LONDON_1025, rules=(), matches_found=1,
                      teams_found=("South Africa", "England"))
        values.update(changes)
        return report.ReportInfo(**values)

    def test_report_with_a_match(self):
        self.assertEqual(report.text_report([sa_eng()], self.info()), f"""\
Cricket Score Monitor
Competition: England tour of South Africa 2026/27 (league 24198)
Generated:   17 Dec 2026 10:25 GMT
Rules:       None (every match)
Matches:     1 of 1

{SA_ENG_DISPLAY}
""")

    def test_matches_are_separated_by_a_blank_line(self):
        matches = board("scoreboard_8828_first_class.json", "8828").matches
        text = report.text_report(matches, self.info(matches_found=3))
        self.assertIn("Matches:     3 of 3", text)
        self.assertEqual(text.count("\n\n"), 3)  # after the header, then between the three matches

    def test_rules_are_listed(self):
        text = report.text_report([sa_eng()], self.info(rules=("Only matches involving England",)))
        self.assertIn("Rules:       Only matches involving England\n", text)

    def test_no_matches_in_the_competition(self):
        text = report.text_report([], self.info(league_name="Indian Premier League", matches_found=0))
        self.assertTrue(text.endswith("Matches:     0 of 0\n\nESPN lists no current matches for Indian Premier League.\n"))

    def test_no_match_passed_the_rules_lists_the_teams(self):
        text = report.text_report([], self.info(rules=("Only matches involving Australia",)))
        self.assertTrue(text.endswith(
            "No match passed the rules (1 match checked).\nTeams in this scoreboard: South Africa, England\n"))


class FakeClient:
    def __init__(self, fixture: str) -> None:
        self.data = load_fixture(fixture)
        self.calls: list[str] = []

    def get_scoreboard(self, league_id: str) -> dict:
        self.calls.append(league_id)
        return self.data


class ConsoleDisplayTests(unittest.TestCase):
    def test_show_matches_lists_each_match(self):
        out = io.StringIO()
        cricket_monitor.show_matches("England tour of South Africa 2026/27", [sa_eng()], timezone.utc, out)
        self.assertEqual(out.getvalue(),
                         f"England tour of South Africa 2026/27: 1 match (times in UTC)\n\n{SA_ENG_DISPLAY}\n\n")

    def test_show_matches_with_none(self):
        out = io.StringIO()
        cricket_monitor.show_matches("Indian Premier League", [], timezone.utc, out)
        self.assertEqual(out.getvalue(), "Indian Premier League: 0 matches (times in UTC)\n\n")


@mock.patch.object(cricket_monitor, "configure_logging")  # keep automation.log out of the project
@mock.patch.object(cricket_monitor, "DEFAULT_CONFIG_FILE", Path(tempfile.gettempdir()) / "no-such-cricscores.json")
class FullRunTests(unittest.TestCase):
    def run_main(self, fixture: str, *argv: str) -> tuple[int, str, FakeClient]:
        client, out = FakeClient(fixture), io.StringIO()
        with mock.patch.object(cricket_monitor, "EspnClient", return_value=client), redirect_stdout(out):
            code = cricket_monitor.main(list(argv))
        return code, out.getvalue(), client

    def test_writes_the_report_and_shows_the_matches(self, _logging):
        path = Path(tempfile.mkdtemp()) / "cricket_report.txt"
        code, out, client = self.run_main("scoreboard_24198_test_match.json",
                                          "--league", "24198", "--output", str(path))
        self.assertEqual(code, cricket_monitor.EXIT_OK)
        self.assertEqual(client.calls, ["24198"])
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("Cricket Score Monitor\nCompetition: England tour of South Africa 2026/27"))
        for line in ("South Africa (yet to bat) v England 136/0 (28 ov)", "Status: Lunch (Day 1)"):
            self.assertIn(line, text)
            self.assertIn(line, out)
        self.assertIn(f"Report written to {path.resolve()}", out)

    def test_off_season_league_still_writes_a_report(self, _logging):
        path = Path(tempfile.mkdtemp()) / "cricket_report.txt"
        code, out, _ = self.run_main("scoreboard_8048_off_season.json", "--league", "8048", "--output", str(path))
        self.assertEqual(code, cricket_monitor.EXIT_OK)
        self.assertIn("ESPN lists no current matches for Indian Premier League.", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
