"""TVmaze HTTP client.

This is the only module that knows TVmaze URLs. It wraps one shared
``requests.Session`` with:

* an in-memory TTL cache (TVmaze caches server-side for up to an hour, so a
  one-hour local cache loses nothing),
* a client-side rate limiter that stays under TVmaze's 20 calls / 10 seconds,
* retry with exponential back-off on HTTP 429 and 5xx,
* friendly ``TVMazeError`` messages that are safe to show to users.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from typing import Any

import requests

from cache import MISSING, TTLCache
from config import (
    API_ROOT,
    BACKOFF_SECONDS,
    CACHE_TTL_SECONDS,
    MAX_RETRIES,
    PROFILE_EMBEDS,
    RATE_LIMIT_MAX_CALLS,
    RATE_LIMIT_WINDOW_SECONDS,
    SUMMARY_EMBEDS,
    TIMEOUT_SECONDS,
    USER_AGENT,
)

log = logging.getLogger(__name__)


class TVMazeError(RuntimeError):
    """A failed request, with a message that is safe to show to users."""


class TVMazeClient:
    """Small, resilient, cached client for the TVmaze endpoints ShowScout uses."""

    def __init__(
        self,
        session: requests.Session | None = None,
        *,
        cache_ttl: float = CACHE_TTL_SECONDS,
        max_calls: int = RATE_LIMIT_MAX_CALLS,
        window: float = RATE_LIMIT_WINDOW_SECONDS,
        backoff: float = BACKOFF_SECONDS,
        timeout: float = TIMEOUT_SECONDS,
    ) -> None:
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.max_calls = max_calls
        self.window = window
        self.backoff = backoff
        self.timeout = timeout
        self._cache = TTLCache(cache_ttl)
        self._calls: deque[float] = deque()
        self._rate_lock = threading.Lock()

    # ------------------------------------------------------------------ core

    @staticmethod
    def _cache_key(path: str, params: dict[str, Any] | None) -> tuple[Any, ...]:
        items = tuple(
            (key, tuple(value) if isinstance(value, (list, tuple)) else value)
            for key, value in sorted((params or {}).items())
        )
        return path, items

    def clear_cache(self) -> None:
        self._cache.clear()

    def get(self, path: str, params: dict[str, Any] | None = None, *, use_cache: bool = True) -> Any:
        """GET a TVmaze path, served from cache when fresh. Returns None on 404.

        Pass ``use_cache=False`` for large one-off reads (the show index) that
        would only fill the in-memory cache.
        """
        if not use_cache:
            return self._request(path, params)
        key = self._cache_key(path, params)
        data = self._cache.get(key)
        if data is MISSING:
            data = self._request(path, params)
            self._cache.set(key, data)
        return data

    def _throttle(self) -> None:
        """Block until a call fits inside the rolling rate-limit window."""
        with self._rate_lock:
            while True:
                now = time.monotonic()
                while self._calls and now - self._calls[0] >= self.window:
                    self._calls.popleft()
                if len(self._calls) < self.max_calls:
                    self._calls.append(now)
                    return
                time.sleep(max(0.0, self.window - (now - self._calls[0])))

    def _get_list(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        data = self.get(path, params)
        return data if isinstance(data, list) else []

    def _get_dict(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
        data = self.get(path, params)
        return data if isinstance(data, dict) else None

    def _request(self, path: str, params: dict[str, Any] | None) -> Any:
        url = f"{API_ROOT}/{path.lstrip('/')}"
        for attempt in range(MAX_RETRIES):
            self._throttle()
            try:
                response = self.session.get(url, params=params, timeout=self.timeout)
            except requests.Timeout as exc:
                log.warning("TVmaze timeout for %s", path)
                raise TVMazeError("TVmaze took too long to respond. Please try again.") from exc
            except requests.ConnectionError as exc:
                log.warning("TVmaze connection error for %s", path)
                raise TVMazeError(
                    "Can't reach TVmaze. Check your internet connection and try again."
                ) from exc

            status = response.status_code
            if status == 404:
                return None
            if status == 429 or status >= 500:
                log.warning("TVmaze returned %s for %s (attempt %s)", status, path, attempt + 1)
                if attempt < MAX_RETRIES - 1:
                    time.sleep(self.backoff * 2**attempt)
                    continue
                if status == 429:
                    raise TVMazeError("TVmaze is busy right now. Please try again in a moment.")
                raise TVMazeError("TVmaze is temporarily unavailable. Please try again shortly.")
            if status >= 400:
                log.warning("TVmaze returned %s for %s", status, path)
                raise TVMazeError("TVmaze couldn't complete that request.")
            try:
                return response.json()
            except ValueError as exc:
                log.warning("TVmaze sent invalid JSON for %s", path)
                raise TVMazeError("TVmaze sent an unexpected response.") from exc
        raise TVMazeError("TVmaze is busy right now. Please try again in a moment.")

    # ------------------------------------------------------------- endpoints

    def search_shows(self, query: str) -> list[dict[str, Any]]:
        """Fuzzy search. Returns up to ten ``{"score", "show"}`` results."""
        return self._get_list("search/shows", {"q": query})

    def lookup_imdb(self, imdb_id: str) -> dict[str, Any] | None:
        """Find a show from an IMDb id such as ``tt0903747``."""
        return self._get_dict("lookup/shows", {"imdb": imdb_id})

    def get_show(self, show_id: int, embeds: tuple[str, ...] = PROFILE_EMBEDS) -> dict[str, Any] | None:
        """A show, with the requested ``_embedded`` resources."""
        return self._get_dict(f"shows/{int(show_id)}", {"embed[]": list(embeds)} if embeds else None)

    def get_show_index(self, page: int) -> list[dict[str, Any]] | None:
        """One page (about 250 shows, by id) of TVmaze's full show index; None past the last page.

        Not cached: catalogue.py keeps its own trimmed copy on disk.
        """
        data = self.get("shows", {"page": int(page)}, use_cache=False)
        return data if isinstance(data, list) else None

    def get_episode_count(self, show_id: int) -> int:
        """Number of episodes TVmaze lists for a show (specials excluded)."""
        data = self.get(f"shows/{int(show_id)}/episodes")
        return len(data) if isinstance(data, list) else 0

    def get_show_summary(self, show_id: int) -> dict[str, Any] | None:
        """A show with only its next and previous episode (for the watchlist)."""
        return self.get_show(show_id, SUMMARY_EMBEDS)

    def get_person(self, person_id: int) -> dict[str, Any] | None:
        return self._get_dict(f"people/{int(person_id)}")

    def get_person_credits(self, person_id: int) -> list[dict[str, Any]]:
        """Cast credits, each with its show embedded."""
        return self._get_list(f"people/{int(person_id)}/castcredits", {"embed": "show"})

    def get_schedule(self, country: str, date: str) -> list[dict[str, Any]]:
        """Broadcast TV schedule for a country (ISO 3166-1 code) and YYYY-MM-DD date."""
        return self._get_list("schedule", {"country": country, "date": date})

    def get_web_schedule(self, date: str, country: str | None = None) -> list[dict[str, Any]]:
        """Streaming schedule for a date; global when no country is given."""
        params: dict[str, Any] = {"date": date}
        if country:
            params["country"] = country
        return self._get_list("schedule/web", params)

client = TVMazeClient()
