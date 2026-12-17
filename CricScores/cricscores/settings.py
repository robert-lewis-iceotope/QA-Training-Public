"""Settings for one run: what they are, where they come from and how they're checked.

Settings holds every value a user may change without editing code. Its
defaults fill in any key the configuration file leaves out. Values arrive in
this order, later ones winning:

    1. the defaults below
    2. config.json (or the file given with --config)    <- load_settings()
    3. command-line options such as --league and --team <- cricket_monitor.py

To add a setting: add a field with a default here, check it in validate(),
and document it in README.md and in AUTOMATION_DEFINITION.md, section 3.
load_settings() reads it from the configuration file without further
changes, as long as its type is str, Path, int or float.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, fields, replace
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .errors import ConfigError

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_FILE = PROJECT_DIR / "config.json"
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")
MATCH_STATUSES = ("all", "completed", "in_progress", "scheduled_today")


@dataclass(frozen=True)
class Settings:
    """Every user-changeable value for one run of the monitor."""

    league_id: str = ""  # ESPN competition number, e.g. "24198". Required.
    team_filter: str = ""  # Team name or abbreviation to report on; "" means every team.
    match_status: str = "all"  # Which matches to keep by state: one of MATCH_STATUSES.
    min_innings_total: int = 0  # Keep only matches with an innings this big; 0 switches it off.
    output_file: Path = Path("cricket_report.txt")
    log_file: Path = Path("automation.log")
    log_level: str = "INFO"
    # IANA time zone name that defines "today" and the times in the report,
    # e.g. "Europe/London". "" means this computer's own time zone.
    timezone: str = ""
    request_timeout: float = 10.0  # seconds to wait for ESPN


SETTING_NAMES = tuple(f.name for f in fields(Settings))
# With `from __future__ import annotations`, field types are the strings
# written above ("str", "Path", ...); _convert() uses them to check values.
_FIELD_TYPES = {f.name: f.type for f in fields(Settings)}
DEFAULT_LOG_FILE = PROJECT_DIR / Settings().log_file


def load_settings(path: Path) -> Settings:
    """Read the JSON configuration file at `path` into Settings.

    Keys the file leaves out keep their defaults. Relative paths in the file
    are relative to the file's own folder, so a run behaves the same from any
    working directory. Raises ConfigError, saying which file and what to fix,
    if the file is missing or unreadable, isn't valid JSON, has a key that
    isn't a setting (usually a typo) or has a value of the wrong type.
    """
    try:
        # utf-8-sig also accepts the byte-order mark Notepad may add.
        raw = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise ConfigError(
            f"Configuration file not found: {path}. Create it (README.md has an example) "
            "or name another file with --config."
        ) from None
    except OSError as exc:
        raise ConfigError(f"Can't read the configuration file {path}: {exc.strerror or exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigError(
            f"{path} is not valid JSON: {exc.msg} at line {exc.lineno}, column {exc.colno}."
        ) from exc
    if not isinstance(data, dict):
        raise ConfigError(f'{path} must contain a JSON object, such as {{"league_id": "24198"}}.')

    unknown = [key for key in data if key not in SETTING_NAMES]
    if unknown:
        raise ConfigError(
            f"{path} has unknown setting(s): {', '.join(unknown)}. "
            f"Valid settings are: {', '.join(SETTING_NAMES)}."
        )
    values = {name: _convert(name, value, path) for name, value in data.items()}
    return resolve_paths(replace(Settings(), **values), path.parent)


def _convert(name: str, value: Any, path: Path) -> Any:
    """Check one value from the file against the setting's type, and convert it."""
    kind = _FIELD_TYPES[name]
    is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "str":
        if isinstance(value, str):
            return value
        if name == "league_id" and isinstance(value, int) and not isinstance(value, bool):
            return str(value)  # accept "league_id": 24198 as well as "24198"
        expected = "text in double quotes"
    elif kind == "Path":
        if isinstance(value, str) and value.strip():
            return Path(value.strip())
        expected = "a file name in double quotes"
    elif kind == "int":
        if is_number and float(value).is_integer():
            return int(value)
        expected = "a whole number"
    elif kind == "float":
        if is_number:
            return float(value)
        expected = "a number"
    else:  # pragma: no cover - a new field type needs a branch here
        raise TypeError(f"Settings.{name} has type {kind}, which load_settings can't read")
    raise ConfigError(f"In {path}, {name} must be {expected}, not {json.dumps(value)}.")


def with_overrides(settings: Settings, **values: Any) -> Settings:
    """Return a copy of `settings` with every non-None value in `values` applied."""
    unknown = set(values) - set(SETTING_NAMES)
    if unknown:
        raise ConfigError(f"Unknown setting(s): {', '.join(sorted(unknown))}")
    changes = {name: value for name, value in values.items() if value is not None}
    return replace(settings, **changes) if changes else settings


def resolve_paths(settings: Settings, base_dir: Path) -> Settings:
    """Make the file paths in `settings` absolute, relative to `base_dir`."""
    return replace(
        settings,
        output_file=(base_dir / settings.output_file).resolve(),
        log_file=(base_dir / settings.log_file).resolve(),
    )


def validate(settings: Settings) -> Settings:
    """Check settings before anything uses them; raise ConfigError if any is wrong."""
    league = settings.league_id.strip()
    if not league:
        raise ConfigError(
            "No league ID. Set league_id in config.json or pass --league. "
            "Run with --list-competitions to see current IDs."
        )
    if not league.isdigit():
        raise ConfigError(f"league_id must be a number such as 24198, not {settings.league_id!r}.")
    status = settings.match_status.strip().lower()
    if status not in MATCH_STATUSES:
        raise ConfigError(f"match_status must be one of {', '.join(MATCH_STATUSES)}, not {settings.match_status!r}.")
    if settings.min_innings_total < 0:
        raise ConfigError("min_innings_total must be 0 (off) or a number of runs.")
    if settings.log_level.upper() not in LOG_LEVELS:
        raise ConfigError(f"log_level must be one of {', '.join(LOG_LEVELS)}, not {settings.log_level!r}.")
    if settings.request_timeout <= 0:
        raise ConfigError("request_timeout must be a number of seconds greater than 0.")
    resolve_timezone(settings)  # raises ConfigError for an unknown zone
    return replace(
        settings,
        league_id=league,
        team_filter=settings.team_filter.strip(),
        match_status=status,
        log_level=settings.log_level.upper(),
        timezone=settings.timezone.strip(),
    )


def resolve_timezone(settings: Settings) -> tzinfo:
    """The time zone that defines "today": the configured one, or this computer's."""
    name = settings.timezone.strip()
    if not name:
        local = datetime.now().astimezone().tzinfo
        if local is None:  # pragma: no cover - astimezone always sets one
            raise ConfigError("Could not work out this computer's time zone; set timezone in config.json.")
        return local
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ConfigError(
            f"Unknown timezone {settings.timezone!r}. Use an IANA name such as Europe/London."
        ) from exc
