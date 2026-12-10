"""HTTP client for TVmaze."""

from __future__ import annotations

import time
from typing import Any

import requests


API_ROOT = "https://api.tvmaze.com"


class TVMazeError(RuntimeError):
    """User-facing TVmaze client error."""


class TVMazeClient:
    """Resilient TVmaze client with connection reuse and basic throttling."""

    def __init__(self, session: requests.Session | None = None) -> None:
        self.session = session or requests.Session()
        self.session.headers.update(
            {"User-Agent": "ShowScout/1.0 (github.com/robert-lewis-iceotope)"}
        )
        self.last_request = 0.0

    def _get(
        self, path: str, params: dict[str, str] | None = None
    ) -> Any:
        elapsed = time.monotonic() - self.last_request
        if elapsed < 0.12:
            time.sleep(0.12 - elapsed)

        for attempt in range(3):
            self.last_request = time.monotonic()
            try:
                response = self.session.get(
                    f"{API_ROOT}/{path}",
                    params=params,
                    timeout=5,
                )
            except requests.Timeout as exc:
                raise TVMazeError(
                    "The TVmaze service took too long to respond."
                ) from exc
            except requests.ConnectionError as exc:
                raise TVMazeError(
                    "Network unavailable. Check your connection and try again."
                ) from exc

            if response.status_code == 429:
                if attempt < 2:
                    time.sleep(attempt + 1)
                    continue
                raise TVMazeError("TVmaze is busy. Please try again shortly.")
            if response.status_code >= 500:
                if attempt < 2:
                    time.sleep(attempt + 1)
                    continue
                raise TVMazeError("TVmaze is temporarily unavailable.")
            if response.status_code == 404:
                return None

            try:
                response.raise_for_status()
                return response.json()
            except requests.JSONDecodeError as exc:
                raise TVMazeError(
                    "TVmaze returned an unexpected response."
                ) from exc
            except requests.HTTPError as exc:
                raise TVMazeError(
                    "TVmaze could not complete that request."
                ) from exc

        raise TVMazeError("TVmaze is busy. Please try again shortly.")

    def search_shows(self, query: str) -> list[dict[str, Any]]:
        """Return up to ten show matches for a search query."""
        data = self._get("search/shows", {"q": query})
        return data[:10] if isinstance(data, list) else []

    def get_profile(self, show_id: int) -> dict[str, Any] | None:
        """Return a show with episodes, cast and next episode embedded."""
        path = f"shows/{show_id}?embed[]=episodes&embed[]=cast&embed[]=nextepisode"
        data = self._get(path)
        return data if isinstance(data, dict) else None

    def get_seasons(self, show_id: int) -> list[dict[str, Any]]:
        """Return the show's seasons."""
        data = self._get(f"shows/{show_id}/seasons")
        return data if isinstance(data, list) else []

    def get_person_cast_credits(
        self, person_id: int
    ) -> list[dict[str, Any]]:
        """Return a person's acting credits with show details embedded."""
        data = self._get(
            f"people/{person_id}/castcredits",
            {"embed": "show"},
        )
        return data if isinstance(data, list) else []
