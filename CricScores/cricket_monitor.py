"""Cricket Score Monitor: fetch a competition's scores from ESPN, filter them and write a report.

Usage (from the CricScores folder):

    py cricket_monitor.py                      # use config.json
    py cricket_monitor.py --league 24198 --team England
    py cricket_monitor.py --status completed --output results.txt
    py cricket_monitor.py --config other.json
    py cricket_monitor.py --list-competitions  # current league IDs

Exit codes: 0 done; 1 a problem the user can fix (the message says what);
2 bad command-line options.

This file only wires the stages together. The work happens in the
cricscores package; guideline.md says what goes where.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from collections.abc import Sequence
from datetime import datetime, tzinfo
from pathlib import Path
from typing import TextIO

from cricscores import __version__, parser, report, rules
from cricscores.errors import MonitorError
from cricscores.espn_client import EspnClient
from cricscores.log_setup import configure_logging
from cricscores.models import Match, Scoreboard
from cricscores.settings import (
    DEFAULT_CONFIG_FILE,
    DEFAULT_LOG_FILE,
    MATCH_STATUSES,
    PROJECT_DIR,
    Settings,
    load_settings,
    resolve_paths,
    resolve_timezone,
    validate,
    with_overrides,
)

log = logging.getLogger("cricket_monitor")

EXIT_OK, EXIT_USER_ERROR = 0, 1  # argparse exits with 2 for bad options


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Report cricket scores from ESPN for one competition.")
    ap.add_argument("--config", type=Path, help=f"configuration file (default: {DEFAULT_CONFIG_FILE.name})")
    ap.add_argument("--league", help="ESPN league ID; overrides league_id in the configuration")
    ap.add_argument("--team", help="only report matches involving this team; overrides team_filter")
    ap.add_argument("--status", choices=MATCH_STATUSES, help="only report matches in this state; overrides match_status")
    ap.add_argument("--output", type=Path, help="report file; overrides output_file")
    ap.add_argument("--list-competitions", action="store_true",
                    help="list the competitions ESPN is covering now, with their league IDs, and exit")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return ap.parse_args(argv)


def config_source(args: argparse.Namespace, default_config: Path | None = None) -> Path | None:
    """The configuration file this run reads, or None if it runs on defaults and options alone.

    A file named with --config must exist. The default config.json is
    optional, so a run with --league works without one.
    """
    if args.config is not None:
        return args.config
    default_config = default_config or DEFAULT_CONFIG_FILE
    return default_config if default_config.exists() else None


def build_settings(args: argparse.Namespace, default_config: Path | None = None) -> Settings:
    """Defaults, then the configuration file, then command-line options; then validate."""
    source = config_source(args, default_config)
    settings = load_settings(source) if source else resolve_paths(Settings(), PROJECT_DIR)
    output = args.output.resolve() if args.output else None
    settings = with_overrides(settings, league_id=args.league, team_filter=args.team,
                              match_status=args.status, output_file=output)
    return validate(settings)


def run(settings: Settings, client: EspnClient, now: datetime, out: TextIO | None = None) -> Path:
    """Fetch, extract, filter, show the matches on `out` (default: the console) and
    write the report. Returns the report's path."""
    log.info("Competition selected: league %s", settings.league_id)
    data = client.get_scoreboard(settings.league_id)
    board = parser.parse_scoreboard(data, settings.league_id)

    ctx = rules.RuleContext(settings=settings, now=now, tz=resolve_timezone(settings))
    active = rules.enabled_rules(settings)
    kept = rules.apply_rules(board.matches, ctx)
    log.info("Matches processed: %d found in %s, %d kept (rules: %s)", len(board.matches),
             board.league_name, len(kept), ", ".join(r.name for r in active) or "none")
    _warn_if_team_not_found(settings, board)

    show_matches(board.league_name, kept, ctx.tz, out)
    info = report.ReportInfo(
        league_id=board.league_id,
        league_name=board.league_name,
        generated_at=now.astimezone(ctx.tz),
        rules=tuple(r.describe(settings) for r in active),
        matches_found=len(board.matches),
        teams_found=_team_names(board),
    )
    path = report.write_report(settings.output_file, kept, info)
    log.info("Output file created: %s", path)
    return path


def _team_names(board: Scoreboard) -> tuple[str, ...]:
    return tuple(dict.fromkeys(team.name for match in board.matches for team in match.teams))


def _warn_if_team_not_found(settings: Settings, board: Scoreboard) -> None:
    """A team filter that matches no team is usually a typo or the wrong competition."""
    if not settings.team_filter or not board.matches:
        return
    if not any(rules.is_team(team, settings.team_filter) for m in board.matches for team in m.teams):
        log.warning("No team called %r in %s. Teams in this scoreboard: %s", settings.team_filter,
                    board.league_name, ", ".join(_team_names(board)))


def show_matches(league_name: str, matches: Sequence[Match], tz: tzinfo, out: TextIO | None = None) -> None:
    """Print the matches in readable form, with times in `tz`."""
    out = out or sys.stdout
    count = f"{len(matches)} match" + ("" if len(matches) == 1 else "es")
    print(f"{league_name}: {count} (times in {report.zone_label(datetime.now(tz))})", file=out)
    for match in matches:
        print(file=out)
        print(report.format_match(match, tz), file=out)
    print(file=out)


def list_competitions(client: EspnClient) -> None:
    competitions = parser.parse_competitions(client.get_header())
    if not competitions:
        print("ESPN's header feed lists no cricket competitions right now.")
        return
    print(f"{'League ID':>10}  {'Matches':>7}  Competition")
    for comp in competitions:
        print(f"{comp.id:>10}  {comp.match_count:>7}  {comp.name}")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    # Never crash on a character the console can't show (e.g. output piped to a file).
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    configure_logging()  # console only until the settings say where the log file goes

    if args.list_competitions:
        try:
            list_competitions(EspnClient())
        except MonitorError as exc:
            log.error("%s", exc)
            return EXIT_USER_ERROR
        return EXIT_OK

    started = time.monotonic()
    try:
        settings = build_settings(args)
    except MonitorError as exc:
        return _settings_failed(exc)

    try:
        configure_logging(settings.log_file, settings.log_level)
        source = config_source(args)
        log.info("Script started (version %s, config: %s)", __version__,
                 source.resolve() if source else "none, command-line options only")
        path = run(settings, EspnClient(timeout=settings.request_timeout), datetime.now().astimezone())
    except MonitorError as exc:
        log.error("%s", exc)
        log.info("Script finished: failed after %.1f s", time.monotonic() - started)
        return EXIT_USER_ERROR
    except Exception:
        log.exception("Unexpected error. This is a bug: please report it with this log.")
        raise
    log.info("Script finished: success in %.1f s", time.monotonic() - started)
    print(f"Report written to {path}")
    return EXIT_OK


def _settings_failed(exc: MonitorError) -> int:
    """Record a configuration problem in the default log file, since the settings
    that name the log file couldn't be read."""
    try:
        configure_logging(DEFAULT_LOG_FILE)
    except MonitorError:
        pass  # can't open the log either: the console still shows the error
    log.info("Script started (version %s)", __version__)
    log.error("Configuration problem: %s", exc)
    log.info("Script finished: failed")
    return EXIT_USER_ERROR


if __name__ == "__main__":
    sys.exit(main())
