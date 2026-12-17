"""Exceptions the monitor raises on purpose.

Every problem a user can cause or fix (a bad setting, an out-of-date league
ID, ESPN being unreachable, a report file that can't be written) is a
MonitorError whose message tells them what to do. cricket_monitor.main
catches MonitorError, logs it and exits with code 1. Any other exception is a
bug: it is logged with its traceback and the run stops.
"""

from __future__ import annotations


class MonitorError(Exception):
    """A problem the user can act on. str(error) is shown to them as-is."""


class ConfigError(MonitorError):
    """The configuration is missing, unreadable or has a bad value."""


class OutputError(MonitorError):
    """The report or the log file can't be written."""


class ApiError(MonitorError):
    """ESPN could not be reached, or sent something the monitor can't use."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class LeagueNotFoundError(ApiError):
    """ESPN has no scoreboard for this league ID (HTTP 404).

    Usually the series has finished and ESPN has issued a new ID; the header
    feed lists the current ones.
    """
