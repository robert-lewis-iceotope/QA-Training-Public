"""Tests for the extension points: the rule and report registries, the parser's
competition list, and logging setup."""

from __future__ import annotations

import io
import logging
import tempfile
import unittest
from contextlib import redirect_stderr
from datetime import datetime, timezone
from pathlib import Path

from cricscores import report, rules
from cricscores.errors import ConfigError
from cricscores.log_setup import configure_logging, stop_logging
from cricscores.models import Match, MatchState
from cricscores.parser import parse_competitions
from cricscores.settings import Settings
from tests.helpers import load_fixture

NOW = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)


def make_match(match_id: str, state: MatchState = MatchState.COMPLETED) -> Match:
    return Match(id=match_id, league_id="1", name=f"Team {match_id} v Others", description="",
                 match_format="Twenty20", start=NOW, state=state, status_text="")


class RuleRegistryTests(unittest.TestCase):
    def setUp(self):
        # Test the registry on its own, without the real rules registered in rules.py.
        self.saved = dict(rules.RULES)
        rules.RULES.clear()
        self.addCleanup(self.restore)

    def restore(self):
        rules.RULES.clear()
        rules.RULES.update(self.saved)

    def ctx(self, **settings) -> rules.RuleContext:
        return rules.RuleContext(Settings(**settings), NOW, timezone.utc)

    def test_enabled_rules_filter_and_keep_order(self):
        @rules.rule("completed-only", "Only completed", enabled=lambda s: s.team_filter == "on")
        def _completed(match, ctx):
            return match.state is MatchState.COMPLETED

        matches = [make_match("a"), make_match("b", MatchState.IN_PROGRESS), make_match("c")]
        self.assertEqual([m.id for m in rules.apply_rules(matches, self.ctx(team_filter="on"))], ["a", "c"])
        self.assertEqual(len(rules.apply_rules(matches, self.ctx())), 3, "disabled rule must not filter")

    def test_a_match_must_pass_every_enabled_rule(self):
        rules.rule("not-a", "", enabled=lambda s: True)(lambda m, c: m.id != "a")
        rules.rule("not-b", "", enabled=lambda s: True)(lambda m, c: m.id != "b")
        kept = rules.apply_rules([make_match("a"), make_match("b"), make_match("c")], self.ctx())
        self.assertEqual([m.id for m in kept], ["c"])

    def test_duplicate_rule_names_are_refused(self):
        rules.rule("dup", "", enabled=lambda s: True)(lambda m, c: True)
        with self.assertRaises(ValueError):
            rules.rule("dup", "", enabled=lambda s: True)(lambda m, c: True)

    def test_today_uses_the_configured_time_zone(self):
        from zoneinfo import ZoneInfo

        late = datetime(2026, 12, 17, 22, 0, tzinfo=timezone.utc)
        ctx = rules.RuleContext(Settings(), late, ZoneInfo("Australia/Sydney"))
        self.assertEqual(str(ctx.today), "2026-12-18")


class ReportRegistryTests(unittest.TestCase):
    def setUp(self):
        self.saved = dict(report.WRITERS)
        self.addCleanup(lambda: (report.WRITERS.clear(), report.WRITERS.update(self.saved)))
        self.info = report.ReportInfo("1", "Test League", NOW, (), 0)
        self.folder = Path(tempfile.mkdtemp())

    def test_txt_writer_is_registered(self):
        self.assertIn(".txt", report.WRITERS)

    def test_unknown_extension_lists_supported_types(self):
        with self.assertRaisesRegex(ConfigError, r"\.txt"):
            report.render([], self.info, ".pdf")

    def test_write_report_uses_the_writer_for_the_extension(self):
        report.writer(".demo")(lambda matches, info: f"{info.league_name}: {len(matches)}\n")
        path = report.write_report(self.folder / "sub" / "out.DEMO", [make_match("a")], self.info)
        self.assertEqual(path.read_text(encoding="utf-8"), "Test League: 1\n")
        self.assertEqual([p.name for p in path.parent.iterdir()], ["out.DEMO"], "no temporary file left behind")

    def test_failed_render_leaves_existing_report_untouched(self):
        target = self.folder / "out.demo"
        target.write_text("previous report", encoding="utf-8")

        def broken(matches, info):
            raise RuntimeError("boom")

        report.writer(".demo")(broken)
        with self.assertRaises(RuntimeError):
            report.write_report(target, [], self.info)
        self.assertEqual(target.read_text(encoding="utf-8"), "previous report")


class ParseCompetitionsTests(unittest.TestCase):
    def test_lists_competitions_from_the_header_feed(self):
        comps = {c.id: c for c in parse_competitions(load_fixture("header_cricket.json"))}
        self.assertEqual(comps["24198"].name, "England tour of South Africa 2026/27")
        self.assertEqual(comps["8828"].match_count, 3)

    def test_tolerates_missing_and_empty_parts(self):
        self.assertEqual(parse_competitions({}), [])
        header = {"sports": [{"leagues": [{"id": "", "name": "no id"}, {"id": 5, "events": [{}]}]}]}
        self.assertEqual([(c.id, c.name, c.match_count) for c in parse_competitions(header)], [("5", "(no name)", 0)])


class ConsoleLevelTests(unittest.TestCase):
    def test_console_shows_warnings_but_not_info(self):
        self.addCleanup(stop_logging)
        err = io.StringIO()
        with redirect_stderr(err):
            configure_logging(None, "DEBUG")
            logging.getLogger("cricscores.test").info("routine detail")
            logging.getLogger("cricscores.test").warning("a problem")
        self.assertEqual(err.getvalue(), "WARNING: a problem\n")


class LoggingTests(unittest.TestCase):
    def test_writes_to_the_log_file_and_can_be_reconfigured(self):
        log_file = Path(tempfile.mkdtemp()) / "logs" / "automation.log"
        self.addCleanup(stop_logging)  # release the file so Windows can delete it
        with redirect_stderr(io.StringIO()):  # keep the console copy out of the test output
            configure_logging(log_file, "INFO")
            configure_logging(log_file, "INFO")  # second call must not duplicate handlers
            logging.getLogger("cricscores.test").info("Script started")
        for handler in logging.getLogger().handlers:
            handler.flush()
        lines = log_file.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn("INFO    cricscores.test: Script started", lines[0])


if __name__ == "__main__":
    unittest.main()
