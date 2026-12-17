"""Tests for the business rules in cricscores.rules (Part 4)."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from cricscores import rules
from cricscores.models import Match, MatchState, TeamScore
from cricscores.parser import parse_scoreboard
from cricscores.settings import Settings
from tests.helpers import load_fixture

NOW = datetime(2026, 12, 17, 10, 25, tzinfo=timezone.utc)


def ctx(tz=timezone.utc, now=NOW, **settings) -> rules.RuleContext:
    return rules.RuleContext(Settings(**settings), now, tz)


def kept(matches, **settings) -> list[str]:
    return [m.name for m in rules.apply_rules(matches, ctx(**settings))]


SA_ENG = parse_scoreboard(load_fixture("scoreboard_24198_test_match.json"), "24198").matches
PLUNKET = parse_scoreboard(load_fixture("scoreboard_8828_first_class.json"), "8828").matches


class TeamRuleTests(unittest.TestCase):
    def test_full_name_abbreviation_case_and_spaces(self):
        for wanted in ("England", "england", "  ENGLAND ", "ENG", "South Africa", "sa"):
            self.assertEqual(kept(SA_ENG, team_filter=wanted), ["South Africa v England"], wanted)

    def test_whole_names_only(self):
        lions = TeamScore("England Lions", "ENG-L")
        self.assertFalse(rules.is_team(lions, "England"))
        self.assertTrue(rules.is_team(lions, "England Lions"))
        self.assertFalse(rules.is_team(lions, ""))

    def test_team_not_playing(self):
        self.assertEqual(kept(SA_ENG, team_filter="Australia"), [])

    def test_off_without_a_team(self):
        self.assertEqual(len(kept(PLUNKET)), 3)

    def test_description_names_the_team(self):
        self.assertEqual(rules.RULES["team"].describe(Settings(team_filter="England")),
                         "Only matches involving England")


class MatchStatusRuleTests(unittest.TestCase):
    def test_completed(self):
        self.assertEqual(kept(PLUNKET, match_status="completed"),
                         ["Canterbury v Wellington", "Otago v Northern Districts"])

    def test_in_progress(self):
        self.assertEqual(kept(PLUNKET, match_status="in_progress"), ["Central Districts v Auckland"])
        self.assertEqual(kept(SA_ENG, match_status="in_progress"), ["South Africa v England"])

    def test_all_keeps_everything(self):
        self.assertEqual(len(kept(PLUNKET, match_status="all")), 3)

    def fixture(self, start: datetime, state=MatchState.SCHEDULED) -> Match:
        return Match(id="1", league_id="1", name="Gambia v Mali", description="", match_format="T20I",
                     start=start, state=state, status_text="Scheduled")

    def test_scheduled_today_uses_the_configured_time_zone(self):
        evening = self.fixture(datetime(2026, 12, 17, 21, 30, tzinfo=timezone.utc))
        london = ctx(ZoneInfo("Europe/London"), match_status="scheduled_today")
        auckland = ctx(ZoneInfo("Pacific/Auckland"), match_status="scheduled_today")
        # 21:30 UTC on the 17th is still the 17th in London, but 10:30 on the 18th in Auckland,
        # where "today" (10:25 UTC = 23:25) is the 17th.
        self.assertEqual(len(rules.apply_rules([evening], london)), 1)
        self.assertEqual(len(rules.apply_rules([evening], auckland)), 0)

    def test_scheduled_today_skips_other_days_and_started_matches(self):
        tomorrow = self.fixture(datetime(2026, 12, 18, 13, 0, tzinfo=timezone.utc))
        started = self.fixture(datetime(2026, 12, 17, 8, 0, tzinfo=timezone.utc), MatchState.IN_PROGRESS)
        self.assertEqual(rules.apply_rules([tomorrow, started], ctx(match_status="scheduled_today")), [])


class BigInningsRuleTests(unittest.TestCase):
    def test_keeps_matches_with_an_innings_at_or_over_the_total(self):
        self.assertEqual(kept(PLUNKET, min_innings_total=300),
                         ["Canterbury v Wellington", "Otago v Northern Districts"])  # 303 and 411
        self.assertEqual(kept(PLUNKET, min_innings_total=303), ["Canterbury v Wellington", "Otago v Northern Districts"])
        self.assertEqual(kept(PLUNKET, min_innings_total=412), [])

    def test_description(self):
        self.assertEqual(rules.RULES["big_innings"].describe(Settings(min_innings_total=300)),
                         "Only matches with an innings of 300 or more")


class CombinedRuleTests(unittest.TestCase):
    def test_enabled_rules_follow_the_settings(self):
        self.assertEqual(rules.enabled_rules(Settings()), [])
        names = [r.name for r in rules.enabled_rules(
            Settings(team_filter="England", match_status="completed", min_innings_total=300))]
        self.assertEqual(names, ["team", "completed", "big_innings"])

    def test_every_enabled_rule_must_pass(self):
        self.assertEqual(kept(PLUNKET, team_filter="Canterbury", match_status="completed"),
                         ["Canterbury v Wellington"])
        self.assertEqual(kept(PLUNKET, team_filter="Canterbury", match_status="in_progress"), [])


if __name__ == "__main__":
    unittest.main()
