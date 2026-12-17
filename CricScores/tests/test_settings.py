"""Tests for cricscores.settings and the way cricket_monitor combines settings."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import cricket_monitor
from cricscores.errors import ConfigError
from cricscores.settings import (
    Settings,
    resolve_paths,
    resolve_timezone,
    validate,
    with_overrides,
)


class ValidateTests(unittest.TestCase):
    def test_a_league_id_is_required(self):
        with self.assertRaisesRegex(ConfigError, "No league ID"):
            validate(Settings())

    def test_league_id_must_be_a_number(self):
        with self.assertRaisesRegex(ConfigError, "must be a number"):
            validate(Settings(league_id="ipl"))

    def test_trims_values_and_upper_cases_log_level(self):
        checked = validate(Settings(league_id=" 24198 ", team_filter=" England ", log_level="debug"))
        self.assertEqual((checked.league_id, checked.team_filter, checked.log_level), ("24198", "England", "DEBUG"))

    def test_rejects_unknown_log_level(self):
        with self.assertRaisesRegex(ConfigError, "log_level"):
            validate(Settings(league_id="1", log_level="LOUD"))

    def test_rejects_non_positive_timeout(self):
        with self.assertRaisesRegex(ConfigError, "request_timeout"):
            validate(Settings(league_id="1", request_timeout=0))

    def test_rejects_unknown_timezone(self):
        with self.assertRaisesRegex(ConfigError, "Unknown timezone"):
            validate(Settings(league_id="1", timezone="Mars/Olympus"))


class HelperTests(unittest.TestCase):
    def test_with_overrides_ignores_none(self):
        base = Settings(league_id="1", team_filter="England")
        self.assertEqual(with_overrides(base, league_id=None, team_filter="India").team_filter, "India")
        self.assertEqual(with_overrides(base, league_id=None).league_id, "1")

    def test_with_overrides_rejects_unknown_names(self):
        with self.assertRaisesRegex(ConfigError, "team_fliter"):
            with_overrides(Settings(), team_fliter="England")

    def test_resolve_paths_uses_the_base_folder(self):
        base = Path(tempfile.gettempdir())
        resolved = resolve_paths(Settings(), base)
        self.assertEqual(resolved.output_file, (base / "cricket_report.txt").resolve())
        self.assertEqual(resolved.log_file, (base / "automation.log").resolve())

    def test_timezone_by_name_and_local_default(self):
        self.assertEqual(str(resolve_timezone(Settings(timezone="Asia/Kolkata"))), "Asia/Kolkata")
        self.assertIsNotNone(resolve_timezone(Settings()))


class BuildSettingsTests(unittest.TestCase):
    """cricket_monitor.build_settings: defaults, then config file, then options."""

    def setUp(self):
        self.missing = Path(tempfile.gettempdir()) / "cricscores-no-such-config.json"
        self.assertFalse(self.missing.exists())

    def build(self, *argv: str) -> Settings:
        return cricket_monitor.build_settings(cricket_monitor.parse_args(list(argv)), default_config=self.missing)

    def test_without_config_file_or_league_explains_what_to_do(self):
        with self.assertRaisesRegex(ConfigError, "config.json or pass --league"):
            self.build()

    def test_command_line_league_works_without_a_config_file(self):
        settings = self.build("--league", "24198", "--team", "England")
        self.assertEqual((settings.league_id, settings.team_filter), ("24198", "England"))
        self.assertTrue(settings.output_file.is_absolute())

    def test_output_option_is_relative_to_the_working_folder(self):
        settings = self.build("--league", "1", "--output", "out.txt")
        self.assertEqual(settings.output_file, Path("out.txt").resolve())


if __name__ == "__main__":
    unittest.main()
