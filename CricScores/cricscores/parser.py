"""Turning ESPN JSON into the records in models.py.

This is the only module that knows ESPN's field names. Read every field
defensively with .get() and a fallback: fields go missing, and out of season
a scoreboard can contain an empty event object ({}).

Two feeds, two shapes. In the header feed a competitor has displayName
directly and `winner` is a boolean. In the scoreboard the name is under
competitor["team"] and `winner` is the string "true" or "false".
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any

from .models import Competition, Innings, Match, MatchState, Scoreboard, TeamScore

log = logging.getLogger(__name__)

# What goes wrong when a field has an unexpected shape: a missing value we
# can't do without (ValueError), or a list where an object was expected.
_UNREADABLE = (ValueError, TypeError, AttributeError)


def parse_competitions(header: dict[str, Any]) -> list[Competition]:
    """List the competitions in the cricket header feed, in feed order."""
    competitions = []
    for sport in header.get("sports") or []:
        for league in sport.get("leagues") or []:
            league_id = str(league.get("id") or "").strip()
            if not league_id:
                continue
            name = league.get("name") or league.get("abbreviation") or "(no name)"
            events = [event for event in league.get("events") or [] if event]
            competitions.append(Competition(id=league_id, name=name, match_count=len(events)))
    return competitions


def parse_scoreboard(data: dict[str, Any], league_id: str) -> Scoreboard:
    """Build a Scoreboard from one competition's scoreboard JSON.

    AUTOMATION_DEFINITION.md, section 5, maps each field to its place in the
    JSON. Empty events ({}), which ESPN sends out of season, are skipped. An
    event that can't be read is logged and skipped, so one odd match doesn't
    stop the run.
    """
    league = _first(data.get("leagues"))
    league_name = league.get("name") or f"League {league_id}"
    matches = []
    for event in data.get("events") or []:
        if not event:
            continue
        try:
            matches.append(_parse_event(event, league_id))
        except _UNREADABLE as exc:
            event_id = event.get("id", "?") if isinstance(event, dict) else "?"
            log.warning("Skipped match %s in league %s: %s", event_id, league_id, exc)
    return Scoreboard(
        league_id=league_id,
        league_name=league_name,
        matches=tuple(matches),
        match_days=_parse_calendar(league.get("calendar")),
    )


def _parse_event(event: dict[str, Any], league_id: str) -> Match:
    match_id = str(event.get("id") or "").strip()
    if not match_id:
        raise ValueError("it has no match ID")
    competition = _first(event.get("competitions"))
    status = competition.get("status") or event.get("status") or {}
    status_type = status.get("type") or {}
    teams = _parse_teams(competition.get("competitors") or [])
    return Match(
        id=match_id,
        league_id=league_id,
        name=event.get("name") or " v ".join(t.name for t in teams) or "(unnamed match)",
        description=_text(competition.get("description")),
        match_format=(competition.get("class") or {}).get("generalClassCard") or "",
        start=_parse_time(competition.get("date") or event.get("date")),
        state=_parse_state(status_type.get("state")),
        status_text=_text(status_type.get("description") or status_type.get("detail")),
        summary=_text(status.get("summary")),
        session=_text(status.get("session")),
        venue=_text((competition.get("venue") or {}).get("fullName")),
        teams=teams,
    )


def _parse_teams(competitors: list[Any]) -> tuple[TeamScore, ...]:
    """Each side, home side first so the order matches the match name.

    The sort is stable: if ESPN marks neither side as home (or both), its
    own order is kept.
    """
    sides = [(c.get("homeAway") != "home", _parse_team(c)) for c in competitors]
    return tuple(team for _, team in sorted(sides, key=lambda side: side[0]))


def _parse_team(competitor: dict[str, Any]) -> TeamScore:
    team = competitor.get("team") or {}
    return TeamScore(
        name=team.get("displayName") or team.get("name") or "(unknown team)",
        abbreviation=team.get("abbreviation") or "",
        score_text=str(competitor.get("score") or "").strip(),
        innings=_parse_innings(competitor.get("linescores") or []),
        winner=_parse_bool(competitor.get("winner")),
    )


def _parse_innings(linescores: list[Any]) -> tuple[Innings, ...]:
    """The team's own innings, in match order.

    Every team has a linescore row for every innings of the match, including
    the innings it spent fielding; those rows hold zeros (or the other side's
    overs). Only rows with isBatting true belong to the team.
    """
    innings = [
        Innings(
            number=_number(row.get("period"), int),
            runs=_number(row.get("runs"), int),
            wickets=_number(row.get("wickets"), int),
            overs=_number(row.get("overs"), float),
            description=str(row.get("description") or "").strip(),
        )
        for row in linescores
        if isinstance(row, dict) and _parse_bool(row.get("isBatting"))
    ]
    return tuple(sorted(innings, key=lambda i: i.number))


def _parse_state(value: Any) -> MatchState:
    """ESPN's "pre", "in" or "post"; anything else is UNKNOWN rather than an error."""
    try:
        return MatchState(value)
    except ValueError:
        return MatchState.UNKNOWN


def _parse_time(value: Any) -> datetime:
    """A timezone-aware datetime from ESPN's UTC timestamps.

    ESPN writes them with or without seconds ("2026-12-17T08:00Z",
    "2026-12-14T21:30:00Z"). The "Z" is swapped for "+00:00" because
    Python 3.10's fromisoformat doesn't accept "Z".
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError("it has no start time")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"its start time {value!r} can't be read") from exc
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _parse_calendar(values: Any) -> tuple[date, ...]:
    """The league's match days. Unreadable entries are left out."""
    days = set()
    for value in values if isinstance(values, list) else []:
        try:
            days.add(_parse_time(value).date())
        except ValueError:
            log.debug("Ignored calendar entry %r", value)
    return tuple(sorted(days))


def _text(value: Any) -> str:
    """Display text with runs of spaces collapsed: ESPN sends "Day 1  Session 2"."""
    return " ".join(str(value).split()) if value else ""


def _parse_bool(value: Any) -> bool:
    """ESPN sends some flags as booleans and some as the strings "true"/"false"."""
    return value is True or (isinstance(value, str) and value.strip().lower() == "true")


def _number(value: Any, kind: type[int] | type[float]) -> Any:
    """`value` as an int or float; 0 if it's missing or not a number."""
    try:
        return kind(float(value)) if kind is int else kind(value)
    except (TypeError, ValueError, OverflowError):
        return kind(0)


def _first(items: Any) -> dict[str, Any]:
    """The first object in a JSON list, or {} if there isn't one."""
    if isinstance(items, list) and items and isinstance(items[0], dict):
        return items[0]
    return {}
