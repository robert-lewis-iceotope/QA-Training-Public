"""Business rules: which matches go in the report.

A rule is a function (match, ctx) -> bool that returns True to keep the
match. Register it with @rule(...). Its `enabled` function looks at the
settings and decides whether the rule applies on this run, so each rule is
switched on by its own setting. apply_rules() keeps the matches that pass
every enabled rule, in their original order.

Adding a rule touches nothing outside this file except Settings (for its
setting) and the docs. The rules themselves are at the end of this file;
AUTOMATION_DEFINITION.md, section 6, describes each one.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, tzinfo

from .models import Match, MatchState, TeamScore
from .settings import Settings


@dataclass(frozen=True)
class RuleContext:
    """What a rule may look at besides the match itself."""

    settings: Settings
    # When the run started (timezone-aware). Rules use this instead of calling
    # datetime.now(), so every rule agrees on "today" and tests can fix the time.
    now: datetime
    tz: tzinfo  # the time zone that defines "today"

    @property
    def today(self) -> date:
        """Today's date in the configured time zone."""
        return self.now.astimezone(self.tz).date()


Check = Callable[[Match, RuleContext], bool]


@dataclass(frozen=True)
class Rule:
    name: str  # short id used in the log, e.g. "team"
    # One line for people, shown in the report. It may use the settings, as
    # in "Only matches involving {s.team_filter}".
    description: str
    check: Check
    enabled: Callable[[Settings], bool]

    def describe(self, settings: Settings) -> str:
        """The description with the run's settings filled in."""
        return self.description.format(s=settings)


RULES: dict[str, Rule] = {}


def rule(name: str, description: str, enabled: Callable[[Settings], bool]) -> Callable[[Check], Check]:
    """Register the decorated function as a business rule called `name`."""

    def register(check: Check) -> Check:
        if name in RULES:
            raise ValueError(f"A rule called {name!r} is already registered")
        RULES[name] = Rule(name, description, check, enabled)
        return check

    return register


def enabled_rules(settings: Settings) -> list[Rule]:
    """The rules that apply to a run with these settings, in registration order."""
    return [r for r in RULES.values() if r.enabled(settings)]


def apply_rules(matches: Iterable[Match], ctx: RuleContext) -> list[Match]:
    """Keep the matches that pass every enabled rule."""
    active = enabled_rules(ctx.settings)
    return [m for m in matches if all(r.check(m, ctx) for r in active)]


def is_team(team: TeamScore, wanted: str) -> bool:
    """True if `wanted` is the team's full name or abbreviation, ignoring case and spaces.

    Whole names only, so "England" doesn't match "England Lions".
    """
    wanted = wanted.strip().casefold()
    return bool(wanted) and wanted in (team.name.strip().casefold(), team.abbreviation.strip().casefold())


# --- Rules -------------------------------------------------------------------
# R1 to R5 in AUTOMATION_DEFINITION.md, section 6. R2 to R4 share the
# match_status setting because a match can only be in one state.


@rule("team", "Only matches involving {s.team_filter}", enabled=lambda s: bool(s.team_filter))
def involves_team(match: Match, ctx: RuleContext) -> bool:
    """R1 (option A): either side is the team in team_filter."""
    return any(is_team(team, ctx.settings.team_filter) for team in match.teams)


@rule("completed", "Only completed matches", enabled=lambda s: s.match_status == "completed")
def is_completed(match: Match, ctx: RuleContext) -> bool:
    """R2 (option B): the match has finished."""
    return match.state is MatchState.COMPLETED


@rule("in_progress", "Only matches in progress", enabled=lambda s: s.match_status == "in_progress")
def is_in_progress(match: Match, ctx: RuleContext) -> bool:
    """R3 (option C): the match is under way, including stumps, meal and rain breaks."""
    return match.state is MatchState.IN_PROGRESS


@rule("scheduled_today", "Only fixtures starting today",
      enabled=lambda s: s.match_status == "scheduled_today")
def is_scheduled_today(match: Match, ctx: RuleContext) -> bool:
    """R4: the match hasn't started and starts today, in the configured time zone."""
    return match.state is MatchState.SCHEDULED and match.start.astimezone(ctx.tz).date() == ctx.today


@rule("big_innings", "Only matches with an innings of {s.min_innings_total} or more",
      enabled=lambda s: s.min_innings_total > 0)
def has_big_innings(match: Match, ctx: RuleContext) -> bool:
    """R5 (option D): either side has an innings of at least min_innings_total runs."""
    return any(i.runs >= ctx.settings.min_innings_total for team in match.teams for i in team.innings)
