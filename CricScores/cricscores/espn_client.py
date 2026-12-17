"""The only module that talks to ESPN.

The endpoints are unofficial: they power ESPN's own website and can change
without notice. Keeping URLs, HTTP details and error handling here means a
change at ESPN is a change in one file. Methods return decoded JSON as a dict;
turning it into Match records is parser.py's job.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

import requests

from .errors import ApiError, LeagueNotFoundError

log = logging.getLogger(__name__)

HEADER_URL = "https://site.web.api.espn.com/apis/personalized/v2/scoreboard/header"
SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/cricket/{league_id}/scoreboard"
USER_AGENT = "CricScores-monitor/0.1 (training project)"


class EspnClient:
    """Fetches cricket JSON from ESPN. Pass a session in tests to avoid the network."""

    def __init__(self, timeout: float = 10.0, session: requests.Session | None = None) -> None:
        self.timeout = timeout
        self.session = session if session is not None else requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT

    def get_header(self) -> dict[str, Any]:
        """The cricket header feed: competitions being played now, with their IDs."""
        return self._get_json(HEADER_URL, {"sport": "cricket"})

    def get_scoreboard(self, league_id: str, day: date | None = None) -> dict[str, Any]:
        """One competition's scoreboard.

        Without `day`, ESPN returns the competition's current matches. With
        `day`, it returns that day's matches. ESPN accepts a single day only;
        a date range returns 404.

        Raises LeagueNotFoundError if ESPN doesn't know the ID, and ApiError
        for any other failure.
        """
        if not league_id.isdigit():
            raise ValueError(f"league_id must be digits only, got {league_id!r}")
        params = {"dates": day.strftime("%Y%m%d")} if day else None
        try:
            return self._get_json(SCOREBOARD_URL.format(league_id=league_id), params)
        except ApiError as exc:
            if exc.status == 404:
                raise LeagueNotFoundError(
                    f"ESPN has no scoreboard for league ID {league_id}. League IDs change "
                    "from one series to the next: run with --list-competitions to see "
                    "the current ones.",
                    status=404,
                ) from exc
            raise

    def _get_json(self, url: str, params: dict[str, str] | None = None) -> dict[str, Any]:
        log.debug("GET %s params=%s", url, params)
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
        except requests.Timeout as exc:
            raise ApiError(f"ESPN did not answer within {self.timeout:g} seconds. Try again later.") from exc
        except requests.RequestException as exc:
            raise ApiError(f"Could not reach ESPN ({exc.__class__.__name__}). Check the network connection.") from exc

        if response.status_code != 200:
            raise ApiError(f"ESPN returned HTTP {response.status_code} for {url}.", status=response.status_code)
        try:
            data = response.json()
        except ValueError as exc:
            raise ApiError(f"ESPN sent a response from {url} that is not JSON.") from exc
        if not isinstance(data, dict):
            raise ApiError(f"ESPN sent unexpected JSON from {url} (expected an object).")
        return data
