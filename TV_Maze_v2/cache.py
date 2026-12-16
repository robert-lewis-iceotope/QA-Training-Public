"""A small thread-safe in-memory cache with per-entry expiry.

Used by both API clients (client.py for TVmaze, watch.py for TMDB).
"""

from __future__ import annotations

import threading
import time
from typing import Any, Hashable

MISSING: Any = object()
"""Returned by ``TTLCache.get`` on a miss, so ``None`` can be cached as a value."""


class TTLCache:
    """Maps keys to values that expire ``ttl`` seconds after they are stored.

    With ``max_entries`` set, storing into a full cache first drops expired
    entries and then the oldest ones until there is room.
    """

    def __init__(self, ttl: float, max_entries: int | None = None) -> None:
        self.ttl = ttl
        self.max_entries = max_entries
        self._data: dict[Hashable, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: Hashable) -> Any:
        """The fresh value for ``key``, or ``MISSING``."""
        with self._lock:
            hit = self._data.get(key)
        if hit and hit[0] > time.monotonic():
            return hit[1]
        return MISSING

    def set(self, key: Hashable, value: Any) -> None:
        now = time.monotonic()
        with self._lock:
            if self.max_entries is not None and len(self._data) >= self.max_entries:
                for stale in [k for k, (expires, _) in self._data.items() if expires <= now]:
                    del self._data[stale]
                while len(self._data) >= self.max_entries:
                    del self._data[next(iter(self._data))]  # dicts keep insertion order: oldest first
            self._data[key] = (now + self.ttl, value)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        return len(self._data)

    def __repr__(self) -> str:
        return f"TTLCache(ttl={self.ttl}, entries={self._data!r})"
