"""Plain data records passed between the stages of the monitor.

The parser builds these from ESPN JSON; rules and reports only read them.
Nothing here knows about HTTP, JSON field names or file formats, so each
stage can change without touching the others. Records are frozen: a stage
that needs a different value makes a new record with dataclasses.replace().
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum


class MatchState(str, Enum):
    """Where a match is in its life. Values are ESPN's status.type.state."""

    SCHEDULED = "pre"
    IN_PROGRESS = "in"
    COMPLETED = "post"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Innings:
    """One innings batted by one team."""

    number: int  # ESPN "period": counts innings across the whole match (1-4)
    runs: int
    wickets: int
    # Cricket notation, as ESPN sends it: 28.4 means 28 overs and 4 balls.
    # It is not a decimal, so don't add or average overs as floats.
    overs: float
    description: str = ""  # ESPN text: "all out", "declared", "target reached"...

    @property
    def all_out(self) -> bool:
        """True when all ten wickets fell; the score is then written without wickets."""
        return self.wickets >= 10 or "all out" in self.description.lower()

    @property
    def declared(self) -> bool:
        """True when the batting side declared ("450/8d")."""
        return "declare" in self.description.lower()


@dataclass(frozen=True)
class TeamScore:
    """One side in a match and everything it has scored."""

    name: str  # "South Africa"
    abbreviation: str  # "SA"
    # ESPN's own one-line score, e.g. England's "136/0 (28 ov)".
    # Empty before the team has batted.
    score_text: str = ""
    innings: tuple[Innings, ...] = ()
    winner: bool = False


@dataclass(frozen=True)
class Match:
    """One fixture, live match or result."""

    id: str
    league_id: str
    name: str  # "South Africa v England" (home side first)
    description: str  # "1st Test", "Tour Match"
    match_format: str  # "Test", "First-class", "ODI", "Twenty20"...
    start: datetime  # timezone-aware
    state: MatchState
    status_text: str  # ESPN's short status: "Stumps", "Lunch", "Result", "Scheduled"
    summary: str = ""  # result or situation: "England won toss & batted"
    session: str = ""  # during play: "Day 1" (multi-day matches); otherwise ""
    venue: str = ""
    teams: tuple[TeamScore, ...] = ()  # in the same order as `name`


@dataclass(frozen=True)
class Scoreboard:
    """One competition's scoreboard, as returned for a single day."""

    league_id: str
    league_name: str
    matches: tuple[Match, ...] = ()
    # Days on which the competition has matches (from the league calendar).
    # Use these to look up recent results and upcoming fixtures.
    match_days: tuple[date, ...] = ()


@dataclass(frozen=True)
class Competition:
    """A competition listed in the header feed, used to look up league IDs."""

    id: str
    name: str
    match_count: int = 0
