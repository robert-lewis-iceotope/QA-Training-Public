"""Test and validate the Cricket Score Monitor (Workshop Part 6) and record the results.

Runs two kinds of check and writes them to test_results.txt:

1. The unit tests in tests/. They use saved ESPN responses, so they need no
   network and give the same answer every day.
2. Acceptance checks against the live ESPN API. Each one runs a copy of
   cricket_monitor.py as a user would, with its own config.json in a
   temporary folder, so the project's own report and log are left alone.

The league comes from config.json; a second competition and a valid team are
picked from what ESPN is covering today, so the checks keep working as series
come and go.

Usage (from the CricScores folder):

    py test.py                      # writes test_results.txt
    py test.py --output other.txt

Exit code 0 if every check passed, 1 if any failed.
"""

from __future__ import annotations

import argparse
import io
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from cricscores import __version__, parser
from cricscores.errors import MonitorError
from cricscores.espn_client import EspnClient
from cricscores.report import zone_label
from cricscores.settings import DEFAULT_CONFIG_FILE, PROJECT_DIR

INVALID_LEAGUE = "99999999"  # ESPN answers 404
OUT_OF_SEASON_LEAGUE = "8048"  # the workshop's example ID: the IPL, out of season in December
INVALID_TEAM = "Atlantis XI"
LOG_EVENTS = ("Script started", "Competition selected", "Matches processed", "Output file created", "Script finished")


@dataclass
class Check:
    name: str
    passed: bool
    detail: str


@dataclass
class Run:
    """The result of running cricket_monitor.py once."""

    code: int
    stdout: str
    stderr: str
    report: str | None  # the report's text, or None if there is no report
    log: str

    def summary(self) -> str:
        """The exit code and, for a failed run, the error message the user saw."""
        errors = [line for line in self.stderr.splitlines() if line.startswith("ERROR:")]
        return f"exit {self.code}" + (f"; {errors[-1]}" if errors else "")


@dataclass
class Validation:
    workdir: Path
    monitor_path: Path  # a copy of cricket_monitor.py, so failed runs log to the copy's folder
    checks: list[Check] = field(default_factory=list)
    context: list[str] = field(default_factory=list)

    def record(self, name: str, passed: bool, detail: str) -> None:
        self.checks.append(Check(name, passed, detail))

    def monitor(self, name: str, config: dict | None = None, *args: str, previous_report: str | None = None) -> Run:
        """Run cricket_monitor.py in a fresh folder, with `config` as its config.json."""
        folder = self.workdir / name
        folder.mkdir()
        command = [sys.executable, str(self.monitor_path)]
        if config is not None:
            settings = {"output_file": "cricket_report.txt", "log_file": "automation.log",
                        "timezone": "Europe/London", **config}
            config_path = folder / "config.json"
            config_path.write_text(json.dumps(settings, indent=2), encoding="utf-8")
            command += ["--config", str(config_path)]
        if previous_report is not None:
            (folder / "cricket_report.txt").write_text(previous_report, encoding="utf-8")
        command += list(args)
        done = subprocess.run(command, cwd=folder, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120)
        report, log = folder / "cricket_report.txt", folder / "automation.log"
        return Run(done.returncode, done.stdout, done.stderr,
                   report.read_text(encoding="utf-8") if report.is_file() else None,
                   log.read_text(encoding="utf-8") if log.exists() else "")


# --- Unit tests -----------------------------------------------------------------


def run_unit_tests(results: Validation) -> None:
    stream = io.StringIO()
    suite = unittest.defaultTestLoader.discover(str(PROJECT_DIR / "tests"), top_level_dir=str(PROJECT_DIR))
    outcome = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)
    failed = len(outcome.failures) + len(outcome.errors)
    detail = f"{outcome.testsRun} run, {failed} failed"
    if failed:
        names = [str(test) for test, _ in outcome.failures + outcome.errors]
        detail += ": " + "; ".join(names[:5])
    results.record("Unit tests (offline, saved ESPN data)", outcome.wasSuccessful(), detail)


# --- Live acceptance checks -----------------------------------------------------


def matches_line(report: str | None) -> str:
    for line in (report or "").splitlines():
        if line.startswith("Matches:"):
            return line.split(":", 1)[1].strip()
    return "?"


def kept_count(report: str | None) -> int:
    try:
        return int(matches_line(report).split(" of ")[0])
    except ValueError:
        return -1


def configured_league() -> str:
    try:
        data = json.loads(DEFAULT_CONFIG_FILE.read_text(encoding="utf-8-sig"))
        return str(data.get("league_id") or "").strip()
    except (OSError, ValueError, AttributeError):
        return ""


def pick_leagues_and_team(results: Validation) -> tuple[str, str, str] | None:
    """The configured league, a second current competition, and a team playing in the first."""
    client = EspnClient()
    try:
        competitions = [c for c in parser.parse_competitions(client.get_header()) if c.match_count]
    except MonitorError as exc:
        results.record("ESPN reachable", False, str(exc))
        return None
    first = configured_league() or (competitions[0].id if competitions else "")
    second_comp = next((c for c in competitions if c.id != first), None)
    second = second_comp.id if second_comp else ""
    if not first or not second:
        results.record("ESPN reachable", False, "The header feed lists fewer than two competitions with matches.")
        return None
    try:
        board = parser.parse_scoreboard(client.get_scoreboard(first), first)
    except MonitorError as exc:
        results.record("API returned data", False, f"league {first} from config.json: {exc}")
        return None
    teams = [t.name for m in board.matches for t in m.teams]
    if not teams:
        results.record("API returned data", False,
                       f"league {first} ({board.league_name}) has no current matches; "
                       "update league_id in config.json (py cricket_monitor.py --list-competitions)")
        return None
    results.context.append(f"Leagues:  {first} ({board.league_name}) from config.json;")
    results.context.append(f"          {second} ({second_comp.name}) from the header feed")
    results.context.append(f"Teams:    {teams[-1]} (valid), {INVALID_TEAM} (invalid)")
    return first, second, teams[-1]


def run_live_checks(results: Validation) -> None:
    picked = pick_leagues_and_team(results)
    if picked is None:
        return
    first, second, team = picked

    # Two competitions, the configuration file and the report.
    a = results.monitor("league-a", {"league_id": first})
    results.record("API returned data", a.code == 0 and kept_count(a.report) >= 1,
                   f"league {first}: {matches_line(a.report)} matches; {a.summary()}")
    b = results.monitor("league-b", {"league_id": second})
    results.record("API returned data (second competition)", b.code == 0 and kept_count(b.report) >= 1,
                   f"league {second}: {matches_line(b.report)} matches; {b.summary()}")
    report = a.report or ""
    results.record("Report created",
                   report.startswith("Cricket Score Monitor\n") and "Status:" in report and f"(league {first})" in report,
                   "cricket_report.txt written with header and match details" if a.report else "no report file")
    results.record("Configuration loaded",
                   a.code == 0 and f"(league {first})" in report and any(z in report for z in (" GMT\n", " BST\n")),
                   "league_id and timezone (Europe/London) taken from config.json")

    # Business rules.
    valid = results.monitor("team-valid", {"league_id": first, "team_filter": team})
    blocks = (valid.report or "").split("\n\n")[1:]
    results.record("Team filter worked (valid team)",
                   valid.code == 0 and kept_count(valid.report) >= 1 and all(team in block for block in blocks),
                   f"{team}: {matches_line(valid.report)} matches, each involving {team}")
    invalid = results.monitor("team-invalid", {"league_id": first, "team_filter": INVALID_TEAM})
    results.record("Team filter worked (invalid team)",
                   invalid.code == 0 and kept_count(invalid.report) == 0
                   and "Teams in this scoreboard:" in (invalid.report or "") and "No team called" in invalid.log,
                   f"{INVALID_TEAM}: {matches_line(invalid.report)} matches; report lists the real teams; warning logged")
    status = results.monitor("status-in-progress", {"league_id": first, "match_status": "in_progress"})
    results.record("Business rule: match_status",
                   status.code == 0 and "Rules:       Only matches in progress" in (status.report or ""),
                   f"in_progress: {matches_line(status.report)} matches")

    # Errors.
    bad = results.monitor("league-invalid", {"league_id": INVALID_LEAGUE}, previous_report="previous report")
    results.record("Invalid league ID handled",
                   bad.code == 1 and "--list-competitions" in bad.stderr and bad.report == "previous report"
                   and "Traceback" not in bad.stderr,
                   f"league {INVALID_LEAGUE}: {bad.summary()}; previous report left unchanged")
    old = results.monitor("league-out-of-date", {"league_id": OUT_OF_SEASON_LEAGUE})
    results.record("Out-of-date league ID handled",
                   old.code in (0, 1) and "Traceback" not in old.stderr and (old.code == 1 or old.report is not None),
                   f"league {OUT_OF_SEASON_LEAGUE}: "
                   + (f"report says: {(old.report or '').strip().splitlines()[-1]}" if old.code == 0 else old.summary()))
    missing = results.monitor("config-missing", None, "--config", "missing-config.json")
    fallback_log = results.monitor_path.parent / "automation.log"
    logged = fallback_log.exists() and "Configuration problem" in fallback_log.read_text(encoding="utf-8")
    results.record("Missing configuration file handled",
                   missing.code == 1 and "Configuration file not found" in missing.stderr and logged,
                   missing.summary() + "; recorded in the default automation.log")
    typo = results.monitor("config-typo", {"league_id": first, "team_fliter": team})
    results.record("Invalid configuration handled",
                   typo.code == 1 and "team_fliter" in typo.stderr,
                   f"exit {typo.code}; the error names the unknown key team_fliter and lists the valid settings")

    # Logging.
    missing_events = [event for event in LOG_EVENTS if event not in a.log]
    results.record("Activity logged", not missing_events and "ERROR" in bad.log,
                   "automation.log has: " + ", ".join(LOG_EVENTS)
                   if not missing_events else "missing: " + ", ".join(missing_events))


# --- Results file ---------------------------------------------------------------


def write_results(results: Validation, path: Path, started: datetime) -> None:
    passed = sum(c.passed for c in results.checks)
    width = max(len(c.name) for c in results.checks)
    lines = [
        "Cricket Score Monitor: test results",
        f"Run:      {started:%d %b %Y %H:%M} {zone_label(started)}",
        f"Version:  cricscores {__version__}, Python {platform.python_version()}",
        *results.context,
        "",
        f"{'Test':<{width}}  Result  Detail",
        f"{'-' * width}  ------  {'-' * 40}",
    ]
    lines += [f"{c.name:<{width}}  {'Pass' if c.passed else 'FAIL':<6}  {c.detail}" for c in results.checks]
    lines += ["", f"Summary: {passed} of {len(results.checks)} checks passed."]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Test the Cricket Score Monitor and record the results.")
    ap.add_argument("--output", type=Path, default=PROJECT_DIR / "test_results.txt", help="results file")
    args = ap.parse_args(argv)

    started = datetime.now().astimezone()
    with tempfile.TemporaryDirectory(prefix="cricscores-test-") as workdir:
        app = Path(workdir) / "app"
        shutil.copytree(PROJECT_DIR / "cricscores", app / "cricscores",
                        ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(PROJECT_DIR / "cricket_monitor.py", app)
        results = Validation(Path(workdir), app / "cricket_monitor.py")
        run_unit_tests(results)
        run_live_checks(results)
    write_results(results, args.output, started)

    for check in results.checks:
        print(f"{'Pass' if check.passed else 'FAIL'}  {check.name}")
    failed = [c for c in results.checks if not c.passed]
    print(f"\n{len(results.checks) - len(failed)} of {len(results.checks)} checks passed. Results in {args.output}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
