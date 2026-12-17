"""Tests for reading the configuration file: settings.load_settings (Part 5)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import cricket_monitor
from cricscores.errors import ConfigError
from cricscores.settings import (
    DEFAULT_CONFIG_FILE,
    SETTING_NAMES,
    Settings,
    load_settings,
    validate,
)


class ConfigFileTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def write(self, content, name: str = "config.json") -> Path:
        path = self.folder / name
        text = content if isinstance(content, str) else json.dumps(content)
        path.write_text(text, encoding="utf-8")
        return path

    def test_the_projects_config_json_is_valid(self):
        data = json.loads(DEFAULT_CONFIG_FILE.read_text(encoding="utf-8"))
        self.assertEqual(set(data) - set(SETTING_NAMES), set())
        self.assertIn("league_id", data)
        validate(load_settings(DEFAULT_CONFIG_FILE))

    def test_values_are_read_and_missing_keys_keep_defaults(self):
        settings = load_settings(self.write({"league_id": "24198", "team_filter": "England"}))
        self.assertEqual((settings.league_id, settings.team_filter), ("24198", "England"))
        self.assertEqual((settings.match_status, settings.min_innings_total, settings.request_timeout),
                         ("all", 0, 10.0))

    def test_the_workshop_example_file(self):
        settings = load_settings(self.write(
            {"league_id": "8048", "team_filter": "England", "output_file": "cricket_report.txt"}))
        self.assertEqual(settings.output_file, self.folder.resolve() / "cricket_report.txt")

    def test_relative_paths_are_relative_to_the_config_file(self):
        settings = load_settings(self.write({"output_file": "out/report.txt", "log_file": "logs/run.log"}))
        self.assertEqual(settings.output_file, (self.folder / "out" / "report.txt").resolve())
        self.assertEqual(settings.log_file, (self.folder / "logs" / "run.log").resolve())

    def test_absolute_paths_are_kept(self):
        target = (self.folder / "elsewhere" / "r.txt").resolve()
        self.assertEqual(load_settings(self.write({"output_file": str(target)})).output_file, target)

    def test_numbers_are_accepted_where_sensible(self):
        settings = load_settings(self.write({"league_id": 24198, "min_innings_total": 300.0, "request_timeout": 5}))
        self.assertEqual((settings.league_id, settings.min_innings_total, settings.request_timeout), ("24198", 300, 5.0))

    def test_wrong_types_name_the_setting(self):
        cases = {
            "team_filter": None,
            "min_innings_total": "300",
            "request_timeout": True,
            "output_file": "",
            "match_status": ["completed"],
        }
        for key, value in cases.items():
            with self.subTest(key=key), self.assertRaisesRegex(ConfigError, key):
                load_settings(self.write({key: value}))

    def test_unknown_key_is_reported_with_the_valid_ones(self):
        with self.assertRaises(ConfigError) as caught:
            load_settings(self.write({"league_id": "1", "team_fliter": "England"}))
        message = str(caught.exception)
        self.assertIn("team_fliter", message)
        self.assertIn("team_filter", message)

    def test_missing_file(self):
        with self.assertRaisesRegex(ConfigError, "Configuration file not found"):
            load_settings(self.folder / "nope.json")

    def test_a_folder_instead_of_a_file(self):
        with self.assertRaisesRegex(ConfigError, "Can't read the configuration file"):
            load_settings(self.folder)

    def test_invalid_json_gives_the_line(self):
        with self.assertRaisesRegex(ConfigError, r"not valid JSON: .* line 2"):
            load_settings(self.write('{\n  league_id: "24198"\n}'))

    def test_json_that_is_not_an_object(self):
        with self.assertRaisesRegex(ConfigError, "JSON object"):
            load_settings(self.write(["24198"]))

    def test_byte_order_mark_from_notepad_is_accepted(self):
        path = self.folder / "bom.json"
        path.write_bytes(b"\xef\xbb\xbf" + json.dumps({"league_id": "24198"}).encode())
        self.assertEqual(load_settings(path).league_id, "24198")


class ValidatePart4SettingsTests(unittest.TestCase):
    def test_match_status_is_checked_and_normalised(self):
        self.assertEqual(validate(Settings(league_id="1", match_status=" Completed ")).match_status, "completed")
        with self.assertRaisesRegex(ConfigError, "match_status"):
            validate(Settings(league_id="1", match_status="finished"))

    def test_min_innings_total_cannot_be_negative(self):
        with self.assertRaisesRegex(ConfigError, "min_innings_total"):
            validate(Settings(league_id="1", min_innings_total=-1))


class BuildSettingsWithConfigTests(unittest.TestCase):
    def test_command_line_options_override_the_file(self):
        folder = Path(tempfile.mkdtemp())
        path = folder / "config.json"
        path.write_text(json.dumps({"league_id": "8828", "team_filter": "Otago", "match_status": "completed"}),
                        encoding="utf-8")
        args = cricket_monitor.parse_args(["--config", str(path), "--team", "Canterbury", "--status", "all"])
        settings = cricket_monitor.build_settings(args)
        self.assertEqual((settings.league_id, settings.team_filter, settings.match_status),
                         ("8828", "Canterbury", "all"))

    def test_named_config_file_must_exist(self):
        args = cricket_monitor.parse_args(["--config", str(Path(tempfile.mkdtemp()) / "nope.json")])
        with self.assertRaisesRegex(ConfigError, "not found"):
            cricket_monitor.build_settings(args)


if __name__ == "__main__":
    unittest.main()
