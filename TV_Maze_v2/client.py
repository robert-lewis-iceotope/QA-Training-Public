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
        self.cache_ttl = cache_ttl
        self.max_calls = max_calls
        self.window = window
        self.backoff = backoff
        self.timeout = timeout
        self._cache: dict[tuple[Any, ...], tuple[float, Any]] = {}
        self._cache_lock = threading.Lock()
        self._calls: deque[float] = deque()
        self._rate_lock = threading.Lock()

    # ------------------------------------------------------------------ core

    @staticmethod
    def _cache_key(path: str, params: dict[str, Any] | None) -> tuple[Any, ...]:
        items = []
        for key, value in sorted((params or {}).items()):
            items.append((key, tuple(value) if isinstance(value, (list, tuple)) else value))
        return path, tuple(items)

    def clear_cache(self) -> None:
        with self._cache_lock:
            self._cache.clear()

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET a TVmaze path, served from cache when fresh. Returns None on 404."""
        key = self._cache_key(path, params)
        with self._cache_lock:
            hit = self._cache.get(key)
            if hit and hit[0] > time.monotonic():
                return hit[1]
        data = self._request(path, params)
        with self._cache_lock:
            self._cache[key] = (time.monotonic() + self.cache_ttl, data)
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
        data = self.get("search/shows", {"q": query})
        return data if isinstance(data, list) else []

    def lookup_imdb(self, imdb_id: str) -> dict[str, Any] | None:
        """Find a show from an IMDb id such as ``tt0903747``."""
        data = self.get("lookup/shows", {"imdb": imdb_id})
        return data if isinstance(data, dict) else None

    def get_show(
        self, show_id: int, embeds: tuple[str, ...] = PROFILE_EMBEDS
    ) -> dict[str, Any] | None:
        """A show, with the requested ``_embedded`` resources."""
        params = {"embed[]": list(embeds)} if embeds else None
        data = self.get(f"shows/{int(show_id)}", params)
        return data if isinstance(data, dict) else None

    def get_show_summary(self, show_id: int) -> dict[str, Any] | None:
        """A show with only its next and previous episode (for the watchlist)."""
        return self.get_show(show_id, SUMMARY_EMBEDS)

    def get_person(self, person_id: int) -> dict[str, Any] | None:
        data = self.get(f"people/{int(person_id)}")
        return data if isinstance(data, dict) else None

    def get_person_credits(self, person_id: int) -> list[dict[str, Any]]:
        data = self.get(f"people/{int(person_id)}/castcredits", {"embed": "show"})
        return data if isinstance(data, list) else []

    def get_schedule(self, country: str, date: str) -> list[dict[str, Any]]:
        """Broadcast TV schedule for a country (ISO 3166-1 code) and YYYY-MM-DD date."""
        data = self.get("schedule", {"country": country, "date": date})
        return data if isinstance(data, list) else []

    def get_web_schedule(self, date: str, country: str | None = None) -> list[dict[str, Any]]:
        """Streaming schedule for a date; global when no country is given."""
        params: dict[str, Any] = {"date": date}
        if country:
            params["country"] = country
        data = self.get("schedule/web", params)
        return data if isinstance(data, list) else []


client = TVMazeClient()
