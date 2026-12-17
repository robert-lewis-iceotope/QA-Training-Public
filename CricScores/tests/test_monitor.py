"""Whole runs of cricket_monitor.main with a fake ESPN: the Part 6 test cases from
AUTOMATION_DEFINITION.md, section 8, and the Part 7 log messages.

Each test runs in its own temporary folder with its own config.json, report and
log, using the real logging setup. Nothing here uses the network.
"""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import cricket_monitor
from cricscores.errors import ApiError, LeagueNotFoundError
from cricscores.log_setup import stop_logging
from tests.helpers import load_fixture


class MonitorRunTestCase(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.report = self.folder / "cricket_report.txt"
        self.log = self.folder / "automation.log"
        self.default_log = self.folder / "default.log"
        for name, value in (("DEFAULT_CONFIG_FILE", self.folder / "no-default-config.json"),
                            ("DEFAULT_LOG_FILE", self.default_log)):
            patcher = mock.patch.object(cricket_monitor, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(stop_logging)

    def config(self, **values) -> Path:
        settings = {"output_file": "cricket_report.txt", "log_file": "automation.log",
                    "timezone": "Europe/London", **values}
        path = self.folder / "config.json"
        path.write_text(json.dumps(settings), encoding="utf-8")
        return path

    def main(self, *argv: str, fixture: str = "scoreboard_24198_test_match.json",
             error: Exception | None = None) -> tuple[int, str, str]:
        client = mock.Mock()
        if error is not None:
            client.get_scoreboard.side_effect = error
        else:
            client.get_scoreboard.return_value = load_fixture(fixture)
        client.get_header.return_value = load_fixture("header_cricket.json")
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cricket_monitor, "EspnClient", return_value=client), \
             redirect_stdout(out), redirect_stderr(err):
            code = cricket_monitor.main(list(argv))
        stop_logging()  # release automation.log so the test can read it
        return code, out.getvalue(), err.getvalue()

    def read(self, path: Path) -> str:
        return path.read_text(encoding="utf-8")


class ConfigurationAndRulesTests(MonitorRunTestCase):
    def test_config_file_drives_the_run(self):
        code, out, _ = self.main("--config", str(self.config(league_id="24198", team_filter="England")))
        self.assertEqual(code, cricket_monitor.EXIT_OK)
        report = self.read(self.report)
        self.assertIn("Competition: England tour of South Africa 2026/27 (league 24198)", report)
        self.assertIn("Rules:       Only matches involving England\n", report)
        self.assertIn("Matches:     1 of 1", report)
        self.assertRegex(report, r"Generated:   \d\d \w{3} \d{4} \d\d:\d\d (GMT|BST)")
        self.assertIn(f"Report written to {self.report.resolve()}", out)

    def test_valid_team_by_abbreviation(self):
        code, _, _ = self.main("--config", str(self.config(league_id="24198")), "--team", "eng")
        self.assertEqual(code, 0)
        self.assertIn("Matches:     1 of 1", self.read(self.report))

    def test_invalid_team_writes_a_report_and_warns(self):
        code, _, err = self.main("--config", str(self.config(league_id="24198", team_filter="Atlantis XI")))
        self.assertEqual(code, cricket_monitor.EXIT_OK)
        report = self.read(self.report)
        self.assertIn("Matches:     0 of 1", report)
        self.assertIn("No match passed the rules (1 match checked).", report)
        self.assertIn("Teams in this scoreboard: South Africa, England", report)
        self.assertIn("No team called 'Atlantis XI'", err)
        self.assertIn("WARNING cricket_monitor: No team called 'Atlantis XI'", self.read(self.log))

    def test_status_option_and_big_innings_setting(self):
        config = self.config(league_id="8828", min_innings_total=300)
        code, _, _ = self.main("--config", str(config), "--status", "completed",
                               fixture="scoreboard_8828_first_class.json")
        self.assertEqual(code, 0)
        report = self.read(self.report)
        self.assertIn("Rules:       Only completed matches; Only matches with an innings of 300 or more", report)
        self.assertIn("Matches:     2 of 3", report)
        self.assertNotIn("Central Districts v Auckland", report)

    def test_second_competition_and_off_season_league(self):
        code, _, _ = self.main("--config", str(self.config(league_id="8044")), fixture="scoreboard_8044_t20_live.json")
        self.assertEqual(code, 0)
        self.assertIn("Hobart Hurricanes 157/8 (20 ov) v Brisbane Heat 4/0 (1 ov)", self.read(self.report))
        code, _, _ = self.main("--config", str(self.config(league_id="8048")), fixture="scoreboard_8048_off_season.json")
        self.assertEqual(code, 0)
        self.assertIn("ESPN lists no current matches for Indian Premier League.", self.read(self.report))


class ErrorHandlingTests(MonitorRunTestCase):
    def test_invalid_league_id_keeps_the_previous_report(self):
        self.report.write_text("previous report", encoding="utf-8")
        error = LeagueNotFoundError("ESPN has no scoreboard for league ID 99999999. ... --list-competitions", 404)
        code, out, err = self.main("--config", str(self.config(league_id="99999999")), error=error)
        self.assertEqual(code, cricket_monitor.EXIT_USER_ERROR)
        self.assertEqual(self.read(self.report), "previous report")
        self.assertIn("ERROR: ESPN has no scoreboard for league ID 99999999", err)
        self.assertNotIn("Traceback", err)
        self.assertNotIn("Report written", out)
        log = self.read(self.log)
        self.assertIn("ERROR   cricket_monitor: ESPN has no scoreboard", log)
        self.assertIn("Script finished: failed", log)

    def test_network_failure(self):
        code, _, err = self.main("--config", str(self.config(league_id="24198")),
                                 error=ApiError("Could not reach ESPN (ConnectionError)."))
        self.assertEqual(code, 1)
        self.assertIn("Could not reach ESPN", err)

    def test_missing_configuration_file_is_reported_and_logged(self):
        code, _, err = self.main("--config", str(self.folder / "nope.json"))
        self.assertEqual(code, cricket_monitor.EXIT_USER_ERROR)
        self.assertIn("Configuration file not found", err)
        self.assertIn("Configuration problem: Configuration file not found", self.read(self.default_log))
        self.assertFalse(self.report.exists())

    def test_no_configuration_and_no_league(self):
        code, _, err = self.main()
        self.assertEqual(code, 1)
        self.assertIn("Set league_id in config.json or pass --league", err)

    def test_invalid_json_in_the_configuration(self):
        path = self.folder / "config.json"
        path.write_text('{"league_id": "24198",}', encoding="utf-8")
        code, _, err = self.main("--config", str(path))
        self.assertEqual(code, 1)
        self.assertIn("is not valid JSON", err)

    def test_report_that_cannot_be_written(self):
        (self.folder / "cricket_report.txt").mkdir()  # a folder where the report should go
        code, _, err = self.main("--config", str(self.config(league_id="24198")))
        self.assertEqual(code, 1)
        self.assertIn("Can't write the report", err)

    def test_unexpected_error_is_logged_with_its_traceback(self):
        with self.assertRaises(RuntimeError):
            self.main("--config", str(self.config(league_id="24198")), error=RuntimeError("bug"))
        log = self.read(self.log)
        self.assertIn("Unexpected error", log)
        self.assertIn("Traceback", log)


class LoggingTests(MonitorRunTestCase):
    def test_a_run_logs_the_five_events_in_order(self):
        self.main("--config", str(self.config(league_id="24198", team_filter="England")))
        messages = [line.split(": ", 1)[1] for line in self.read(self.log).splitlines()]
        expected_starts = [
            "Script started (version",
            "Competition selected: league 24198",
            "Matches processed: 1 found in England tour of South Africa 2026/27, 1 kept (rules: team)",
            "Output file created: ",
            "Script finished: success",
        ]
        self.assertEqual(len(messages), len(expected_starts), messages)
        for message, start in zip(messages, expected_starts, strict=True):
            self.assertTrue(message.startswith(start), message)

    def test_runs_are_added_to_the_same_log(self):
        config = str(self.config(league_id="24198"))
        self.main("--config", config)
        self.main("--config", config)
        self.assertEqual(self.read(self.log).count("Script started"), 2)

    def test_log_level_warning_keeps_only_problems(self):
        self.main("--config", str(self.config(league_id="24198", team_filter="Atlantis XI", log_level="WARNING")))
        lines = self.read(self.log).splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn("WARNING", lines[0])


class ListCompetitionsTests(MonitorRunTestCase):
    def test_lists_ids(self):
        code, out, _ = self.main("--list-competitions")
        self.assertEqual(code, 0)
        self.assertIn("24198", out)
        self.assertIn("England tour of South Africa 2026/27", out)

    def test_reports_a_network_failure(self):
        client = mock.Mock()
        client.get_header.side_effect = ApiError("Could not reach ESPN (ConnectionError).")
        err = io.StringIO()
        with mock.patch.object(cricket_monitor, "EspnClient", return_value=client), redirect_stderr(err), \
             redirect_stdout(io.StringIO()):
            code = cricket_monitor.main(["--list-competitions"])
        self.assertEqual(code, 1)
        self.assertIn("Could not reach ESPN", err.getvalue())


if __name__ == "__main__":
    unittest.main()
