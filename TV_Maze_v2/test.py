"""Automated test run for ShowScout (TV_Maze_v2).

Follows the QA checklist:

  Step 1  Run the automation: search TVmaze with the current config settings.
  Step 2  Complete the checklist: verify each item and record PASS/FAIL/MANUAL.
  Step 3  Record the results: failed checks, the issue found, and a space for
          how it was resolved, saved to a text file named with the date and time.

Run from the repo root or this folder:

    py TV_Maze_v2/test.py

Settings live in config.py (TEST_SEARCH_TERM, TEST_MIN_RATING) and the
git-ignored .env file (TEST_RESULTS_DIR, POWER_AUTOMATE_FLOW_URL).
Exit code is 0 when no check failed, 1 otherwise.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

PASS, FAIL, MANUAL, NOT_RUN = "PASS", "FAIL", "MANUAL", "NOT RUN"


@dataclass
class Check:
    name: str
    status: str = NOT_RUN
    evidence: list[str] = field(default_factory=list)
    issue: str = ""


CHECKLIST = [
    "Configuration file exists",
    "API returned data",
    "Results match the search term",
    "Results meet the rating threshold",
    "Output file is created",
    "Power Automate flow triggered",
]


class TestRun:
    def __init__(self) -> None:
        self.started = datetime.now()
        self.checks = {name: Check(name) for name in CHECKLIST}
        self.config: Any = None
        self.settings: dict[str, str] = {}
        self.results: list[dict[str, Any]] = []
        self.matching: list[dict[str, Any]] = []
        self.output_path: Path | None = None

    # ------------------------------------------------------------- helpers

    def _pass(self, name: str, *evidence: str) -> None:
        self.checks[name].status = PASS
        self.checks[name].evidence.extend(evidence)

    def _fail(self, name: str, issue: str, *evidence: str) -> None:
        self.checks[name].status = FAIL
        self.checks[name].issue = issue
        self.checks[name].evidence.extend(evidence)

    # -------------------------------------------------------------- checks

    def check_config(self) -> None:
        name = "Configuration file exists"
        config_file = HERE / "config.py"
        env_file = HERE / ".env"
        if not config_file.is_file():
            self._fail(name, f"{config_file} not found.")
            return
        try:
            import config
        except Exception as exc:  # noqa: BLE001 - any import error is a failed check
            self._fail(name, f"config.py exists but failed to load: {exc!r}")
            return
        self.config = config
        self.settings = {
            "Search term": repr(config.TEST_SEARCH_TERM),
            "Minimum rating": str(config.TEST_MIN_RATING),
            "TVmaze API": config.API_ROOT,
            "Results folder": config.TEST_RESULTS_DIR,
            "TMDB key set": "yes" if config.TMDB_API_KEY else "no",
            "Power Automate URL set": "yes" if config.POWER_AUTOMATE_FLOW_URL else "no",
        }
        self._pass(
            name,
            f"Found and loaded {config_file}",
            f".env {'found' if env_file.is_file() else 'not found (optional)'}: {env_file}",
        )

    def run_automation(self) -> None:
        """Step 1: run the TVmaze search using the current configuration."""
        name = "API returned data"
        if self.config is None:
            self.checks[name].issue = "Skipped: configuration did not load."
            return
        from client import TVMazeClient

        term = self.config.TEST_SEARCH_TERM
        try:
            self.results = TVMazeClient().search_shows(term)
        except Exception as exc:  # noqa: BLE001
            self._fail(name, f"TVmaze search for {term!r} raised {exc!r}")
            return
        if not self.results:
            self._fail(name, f"TVmaze returned no results for {term!r}.")
            return
        self._pass(name, f"TVmaze returned {len(self.results)} result(s) for {term!r}")

    def check_search_match(self) -> None:
        name = "Results match the search term"
        if not self.results:
            self.checks[name].issue = "Skipped: no API data to check."
            return
        term = self.config.TEST_SEARCH_TERM.strip().lower()
        lines = []
        for item in self.results:
            show = item.get("show") or {}
            matched = term in (show.get("name") or "").lower()
            if matched:
                self.matching.append(show)
            lines.append(f"[{'match' if matched else 'no match'}] {show.get('name')} (id {show.get('id')})")
        top = (self.results[0].get("show") or {}).get("name") or ""
        if term in top.lower():
            self._pass(name, f"Top result {top!r} contains the search term", *lines)
        else:
            self._fail(name, f"Top result {top!r} does not contain the search term {term!r}.", *lines)

    def check_rating(self) -> None:
        name = "Results meet the rating threshold"
        if not self.matching:
            self.checks[name].issue = "Skipped: no results matched the search term."
            return
        from services import rating_of

        threshold = float(self.config.TEST_MIN_RATING)
        lines, meeting = [], []
        for show in self.matching:
            rating = rating_of(show)
            ok = rating is not None and rating >= threshold
            if ok:
                meeting.append(show)
            lines.append(f"[{'meets' if ok else 'below'}] {show.get('name')}: rating {rating if rating is not None else 'none'}")
        if meeting:
            self._pass(name, f"{len(meeting)} of {len(self.matching)} matching show(s) rated {threshold} or higher", *lines)
        else:
            self._fail(name, f"No matching show is rated {threshold} or higher.", *lines)

    def check_output_file(self) -> None:
        name = "Output file is created"
        folder = Path(self.config.TEST_RESULTS_DIR) if self.config else HERE / "test_results"
        stamp = self.started.strftime("%Y-%m-%d_%H-%M-%S")
        path = folder / f"TV_Maze_Test_Results_{stamp}.txt"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            path.write_text(self.report(), encoding="utf-8")
        except OSError as exc:
            self._fail(name, f"Could not write {path}: {exc!r}")
            return
        if path.is_file() and path.stat().st_size > 0:
            self.output_path = path
            self._pass(name, f"Created {path} ({path.stat().st_size} bytes)")
        else:
            self._fail(name, f"{path} is missing or empty after writing.")

    def check_power_automate(self) -> None:
        name = "Power Automate flow triggered"
        url = self.config.POWER_AUTOMATE_FLOW_URL if self.config else ""
        if not url:
            check = self.checks[name]
            check.status = MANUAL
            check.evidence.append(
                "No POWER_AUTOMATE_FLOW_URL set. Confirm in Power Automate run history that the flow "
                f"ran for {self.output_path.name if self.output_path else 'the results file'}."
            )
            return
        if self.output_path is None:
            self.checks[name].issue = "Skipped: no output file to report."
            return
        import requests

        payload = {
            "fileName": self.output_path.name,
            "filePath": str(self.output_path),
            "started": self.started.isoformat(timespec="seconds"),
            "failed": [c.name for c in self.checks.values() if c.status == FAIL],
        }
        try:
            response = requests.post(url, json=payload, timeout=15)
        except requests.RequestException as exc:
            self._fail(name, f"Calling the flow failed: {exc!r}")
            return
        if 200 <= response.status_code < 300:
            self._pass(name, f"Flow accepted the request (HTTP {response.status_code})")
        else:
            self._fail(name, f"Flow returned HTTP {response.status_code}: {response.text[:200]}")

    # -------------------------------------------------------------- report

    def report(self) -> str:
        checks = list(self.checks.values())
        failed = [c for c in checks if c.status == FAIL]
        not_run = [c for c in checks if c.status == NOT_RUN]
        out = [
            "ShowScout (TV_Maze_v2) test results",
            "=" * 60,
            f"Test run:  {self.started:%d %b %Y %H:%M:%S}",
            f"Script:    {Path(__file__).resolve()}",
            "",
            "Step 1: Run the automation (configuration used)",
            "-" * 60,
        ]
        out += [f"  {k}: {v}" for k, v in self.settings.items()] or ["  Configuration did not load."]
        out += ["", "Step 2: Checklist", "-" * 60]
        for c in checks:
            box = {PASS: "[x]", FAIL: "[!]", MANUAL: "[?]"}.get(c.status, "[ ]")
            out.append(f"{box} {c.name}: {c.status}")
            out += [f"      {line}" for line in c.evidence]
            if c.issue and c.status != FAIL:
                out.append(f"      {c.issue}")
        out += ["", "Step 3: Record the results", "-" * 60]
        if failed:
            for c in failed:
                out += [
                    f"Failed check:  {c.name}",
                    f"Issue found:   {c.issue}",
                    "How resolved:  ______________________________________ (tester to complete)",
                    "",
                ]
        else:
            out += ["No failed checks.", ""]
        manual = [c.name for c in checks if c.status == MANUAL]
        if manual:
            out += ["Needs manual confirmation: " + ", ".join(manual), ""]
        out += [
            "Check your work",
            "-" * 60,
            f"  All checks completed:  {'yes' if not not_run else 'no (' + ', '.join(c.name for c in not_run) + ')'}",
            f"  Any issues documented: {'yes' if all(c.issue for c in failed) else 'no'} ({len(failed)} failed)",
            f"  Test results recorded: {self.output_path or 'see Output file check'}",
            "",
            f"Summary: {sum(c.status == PASS for c in checks)} passed, {len(failed)} failed, "
            f"{len(manual)} manual, {len(not_run)} not run",
        ]
        return "\n".join(out) + "\n"

    def run(self) -> int:
        self.check_config()
        self.run_automation()
        self.check_search_match()
        self.check_rating()
        self.check_output_file()
        self.check_power_automate()
        if self.output_path:  # rewrite so the file holds the final status of every check
            self.output_path.write_text(self.report(), encoding="utf-8")
        print(self.report())
        return 1 if any(c.status == FAIL for c in self.checks.values()) else 0


if __name__ == "__main__":
    sys.exit(TestRun().run())
