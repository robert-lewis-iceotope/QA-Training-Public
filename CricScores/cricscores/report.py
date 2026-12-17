"""Turning the filtered matches into readable text and the report file.

The report's format follows the output file's extension. Each format is a
function registered with @writer(".ext") that returns the file's text, so
adding one (say .json or .csv for another system to read) means writing one
function; nothing else changes.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, tzinfo
from pathlib import Path

from .errors import ConfigError, OutputError
from .models import Innings, Match, MatchState, TeamScore

TIME_FORMAT = "%d %b %Y %H:%M"  # 17 Dec 2026 08:00


@dataclass(frozen=True)
class ReportInfo:
    """Facts about the run that go in the report's header."""

    league_id: str
    league_name: str
    generated_at: datetime  # timezone-aware, in the configured time zone
    rules: tuple[str, ...]  # descriptions of the rules applied
    matches_found: int  # before the rules were applied
    teams_found: tuple[str, ...] = ()  # every team in the scoreboard, before the rules


Formatter = Callable[[Sequence[Match], ReportInfo], str]
WRITERS: dict[str, Formatter] = {}


def writer(suffix: str) -> Callable[[Formatter], Formatter]:
    """Register the decorated function as the formatter for files ending in `suffix`."""
    suffix = suffix.lower()

    def register(func: Formatter) -> Formatter:
        if suffix in WRITERS:
            raise ValueError(f"A writer for {suffix!r} is already registered")
        WRITERS[suffix] = func
        return func

    return register


def render(matches: Sequence[Match], info: ReportInfo, suffix: str) -> str:
    """The report text for an output file ending in `suffix`."""
    formatter = WRITERS.get(suffix.lower())
    if formatter is None:
        supported = ", ".join(sorted(WRITERS)) or "none yet"
        raise ConfigError(f"Can't write a {suffix or 'extensionless'} report. Supported file types: {supported}.")
    return formatter(matches, info)


def write_report(path: Path, matches: Sequence[Match], info: ReportInfo) -> Path:
    """Write the report to `path` and return it.

    The file is written to a temporary name and then renamed, so a program
    reading the report never sees half of one.
    """
    text = render(matches, info, path.suffix)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    except OSError as exc:
        raise OutputError(f"Can't write the report to {path}: {exc.strerror or exc}") from exc
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp_name, path)
    except BaseException as exc:
        Path(tmp_name).unlink(missing_ok=True)
        if isinstance(exc, OSError):
            raise OutputError(
                f"Can't write the report to {path}: {exc.strerror or exc}. "
                "If it is open in another program, close it and run again."
            ) from exc
        raise
    return path


# --- Readable text -----------------------------------------------------------


def format_match(match: Match, tz: tzinfo | None = None) -> str:
    """One match as readable lines, for the text report and the console.

    Layout (AUTOMATION_DEFINITION.md, section 7):

        South Africa v England (1st Test, The Wanderers Stadium, Johannesburg, started 17 Dec 2026 08:00)
        South Africa (yet to bat) v England 136/0 (28 ov)
        Status: Lunch (Day 1)
        England won toss & batted

    Times are shown in `tz` (UTC if not given). A fixture that hasn't
    started has no score line.
    """
    lines = [_title(match, tz)]
    if match.state is not MatchState.SCHEDULED and match.teams:
        lines.append(" v ".join(format_team(team, match.state) for team in match.teams))
    status = f"Status: {match.status_text or 'Unknown'}"
    if match.session and match.state is MatchState.IN_PROGRESS:
        status += f" ({match.session})"
    lines.append(status)
    if match.summary:
        lines.append(match.summary)
    return "\n".join(lines)


def format_team(team: TeamScore, state: MatchState = MatchState.IN_PROGRESS) -> str:
    """A team and its score: "Canterbury 303 (102.3 ov) & 72/1 (17.4 ov)".

    Built from the innings numbers. If ESPN sent text but no innings, the
    text is used as it comes; with neither, the team hasn't batted.
    """
    if team.innings:
        return f"{team.name} " + " & ".join(format_innings(i) for i in team.innings)
    if team.score_text:
        return f"{team.name} {team.score_text}"
    return f"{team.name} ({'did not bat' if state is MatchState.COMPLETED else 'yet to bat'})"


def format_innings(innings: Innings) -> str:
    """One innings: "325/7 (50 ov)", "303 (102.3 ov)" when all out, "450/8d (130 ov)" declared."""
    score = str(innings.runs) if innings.all_out else f"{innings.runs}/{innings.wickets}"
    if innings.declared:
        score += "d"
    return f"{score} ({format_overs(innings.overs)} ov)"


def format_overs(overs: float) -> str:
    """Overs in cricket notation: 28.0 -> "28", 17.4 -> "17.4" (17 overs and 4 balls)."""
    whole = int(overs)
    balls = round((overs - whole) * 10)
    return str(whole) if balls == 0 else f"{whole}.{balls}"


def zone_label(when: datetime) -> str:
    """A short name for the time zone of `when`: "GMT", "SAST", or "UTC+02:00".

    Windows names its local zone with words ("GMT Standard Time", even in
    summer), so any name with a space is replaced by the UTC offset.
    """
    name = when.tzname() or ""
    if name and " " not in name:
        return name
    offset = when.utcoffset()
    if offset is None:
        return "UTC"
    minutes = int(offset.total_seconds() // 60)
    sign = "+" if minutes >= 0 else "-"
    return f"UTC{sign}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}"


def _title(match: Match, tz: tzinfo | None) -> str:
    start = match.start.astimezone(tz) if tz else match.start
    verb = "starts" if match.state is MatchState.SCHEDULED else "started"
    details = [d for d in (match.description, match.venue) if d]
    details.append(f"{verb} {start:{TIME_FORMAT}}")
    return f"{match.name} ({', '.join(details)})"


# --- Report formats ----------------------------------------------------------


@writer(".txt")
def text_report(matches: Sequence[Match], info: ReportInfo) -> str:
    """The plain-text report: a header about the run, then each match via format_match."""
    when = info.generated_at
    lines = [
        "Cricket Score Monitor",
        f"Competition: {info.league_name} (league {info.league_id})",
        f"Generated:   {when:{TIME_FORMAT}} {zone_label(when)}",
        f"Rules:       {'; '.join(info.rules) or 'None (every match)'}",
        f"Matches:     {len(matches)} of {info.matches_found}",
        "",
    ]
    if matches:
        lines.append("\n\n".join(format_match(m, when.tzinfo) for m in matches))
    else:
        lines.append(_no_matches(info))
    return "\n".join(lines) + "\n"


def _no_matches(info: ReportInfo) -> str:
    if info.matches_found == 0:
        return f"ESPN lists no current matches for {info.league_name}."
    noun = "match" if info.matches_found == 1 else "matches"
    text = f"No match passed the rules ({info.matches_found} {noun} checked)."
    if info.teams_found:
        text += f"\nTeams in this scoreboard: {', '.join(info.teams_found)}"
    return text
