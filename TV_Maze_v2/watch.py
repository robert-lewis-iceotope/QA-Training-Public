"""TMDB "where to watch" client.

TVmaze only records the service that *made* a show (its ``webChannel``), not
where it can be watched today. This module asks TMDB, whose watch-provider data
comes from JustWatch, which services stream, rent or sell a show in one region.

It is optional and fails soft. ``lookup`` never raises; it reports a status:

* ``disabled``    no ``TMDB_API_KEY`` is set, so nothing was asked,
* ``unmatched``   TMDB doesn't know the show (or TVmaze has no IMDb/TVDB id),
* ``unavailable`` TMDB failed (network, bad key, rate limit, odd response),
* ``ok``          TMDB answered; the providers may still be empty.

After a failure TMDB is left alone for a short cool-down, so an outage costs
one slow request rather than one per page view. Answers are cached in memory.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

import requests

from config import (
    CACHE_TTL_SECONDS,
    TMDB_API_KEY,
    TMDB_API_ROOT,
    TMDB_CACHE_MAX_ENTRIES,
    TMDB_FAILURE_COOLDOWN_SECONDS,
    TMDB_TIMEOUT_SECONDS,
    USER_AGENT,
)

log = logging.getLogger(__name__)

DISABLED, UNMATCHED, UNAVAILABLE, OK = "disabled", "unmatched", "unavailable", "ok"


class TMDBUnavailable(Exception):
    """Internal: TMDB couldn't answer. Never leaves this module."""


class TMDBClient:
    """Look up a TVmaze show on TMDB and fetch its watch providers."""

    def __init__(
        self,
        api_key: str | None = None,
        session: requests.Session | None = None,
        *,
        cache_ttl: float = CACHE_TTL_SECONDS,
        timeout: float | tuple[float, float] = TMDB_TIMEOUT_SECONDS,
        cooldown: float = TMDB_FAILURE_COOLDOWN_SECONDS,
        max_entries: int = TMDB_CACHE_MAX_ENTRIES,
    ) -> None:
        self.api_key = (TMDB_API_KEY if api_key is None else api_key).strip()
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.session.headers["Accept"] = "application/json"
        # A v4 "API read access token" is a JWT and goes in a Bearer header;
        # a v3 "API key" goes in the query string.
        if self._uses_bearer():
            self.session.headers["Authorization"] = f"Bearer {self.api_key}"
        self.cache_ttl = cache_ttl
        self.timeout = timeout
        self.cooldown = cooldown
        self.max_entries = max_entries
        self._cache: dict[tuple[Any, ...], tuple[float, Any]] = {}
        self._lock = threading.Lock()
        self._down_until = 0.0

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def _uses_bearer(self) -> bool:
        return self.api_key.startswith("eyJ")

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()
            self._down_until = 0.0

    # ------------------------------------------------------------------ core

    def _fail(self, reason: str, path: str) -> TMDBUnavailable:
        log.warning("TMDB unavailable (%s) for %s; pausing for %ss", reason, path, self.cooldown)
        with self._lock:
            self._down_until = time.monotonic() + self.cooldown
        return TMDBUnavailable(reason)

    def _store(self, key: tuple[Any, ...], data: Any) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._cache) >= self.max_entries:
                for k in [k for k, (expires, _) in self._cache.items() if expires <= now]:
                    del self._cache[k]
                while len(self._cache) >= self.max_entries:
                    del self._cache[next(iter(self._cache))]  # oldest first
            self._cache[key] = (now + self.cache_ttl, data)

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """GET a TMDB path as a dict; ``{}`` on 404. Raises TMDBUnavailable on failure."""
        key = (path, tuple(sorted((params or {}).items())))
        now = time.monotonic()
        with self._lock:
            hit = self._cache.get(key)
            if hit and hit[0] > now:
                return hit[1]
            if now < self._down_until:
                raise TMDBUnavailable("cooling down")
        query = dict(params or {})
        if not self._uses_bearer():
            query["api_key"] = self.api_key
        try:
            response = self.session.get(f"{TMDB_API_ROOT}/{path.lstrip('/')}", params=query, timeout=self.timeout)
        except requests.RequestException as exc:
            raise self._fail(type(exc).__name__, path) from None
        status = response.status_code
        if status == 404:
            data: Any = {}
        elif status >= 400:
            raise self._fail(f"HTTP {status}", path)
        else:
            try:
                data = response.json()
            except ValueError:
                raise self._fail("invalid JSON", path) from None
            if not isinstance(data, dict):
                raise self._fail("unexpected JSON", path)
        self._store(key, data)
        return data

    # ------------------------------------------------------------- endpoints

    def find_tv_id(self, externals: dict[str, Any] | None) -> int | None:
        """TMDB's id for a show, matched on the IMDb or TheTVDB id TVmaze gives."""
        externals = externals if isinstance(externals, dict) else {}
        for field, source in (("imdb", "imdb_id"), ("thetvdb", "tvdb_id")):
            value = str(externals.get(field) or "").strip()
            if not value:
                continue
            results = self.get(f"find/{value}", {"external_source": source}).get("tv_results")
            for result in results if isinstance(results, list) else []:
                tmdb_id = result.get("id") if isinstance(result, dict) else None
                if isinstance(tmdb_id, int) or (isinstance(tmdb_id, str) and tmdb_id.isdigit()):
                    return int(tmdb_id)
        return None

    def lookup(self, show: dict[str, Any], region: str) -> tuple[str, dict[str, Any]]:
        """``(status, providers)`` for a TVmaze show in one region. Never raises.

        ``providers`` is TMDB's region block (``link``, ``flatrate``, ``free``,
        ``ads``, ``rent``, ``buy``); it is ``{}`` unless the status is ``ok``.
        """
        if not self.enabled:
            return DISABLED, {}
        try:
            tmdb_id = self.find_tv_id(show.get("externals"))
            if tmdb_id is None:
                return UNMATCHED, {}
            results = self.get(f"tv/{tmdb_id}/watch/providers").get("results")
            block = results.get(region.upper()) if isinstance(results, dict) else None
            return OK, block if isinstance(block, dict) else {}
        except TMDBUnavailable:
            return UNAVAILABLE, {}
        except Exception:  # noqa: BLE001 - optional data must never break a page
            log.exception("Unexpected error looking up where to watch")
            return UNAVAILABLE, {}


tmdb = TMDBClient()