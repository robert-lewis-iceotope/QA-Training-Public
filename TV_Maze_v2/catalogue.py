"""The charts catalogue: every rated show in TVmaze's index, trimmed and kept on disk.

TVmaze has no "top rated" endpoint, so the charts page ranks shows from its
full index (about 390 pages). Crawling it takes a few minutes at TVmaze's rate
limit, so it happens once, in a background thread, and the result is saved to
``CATALOGUE_PATH``. After that the catalogue loads from disk instantly and is
rebuilt in the background when it is older than ``CATALOGUE_MAX_AGE_DAYS``.

While building, partial results are published every few pages, so the charts
page fills in as it goes. ``snapshot()`` is always safe to call.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import services as svc
from client import TVMazeClient, TVMazeError, client
from config import (
    CATALOGUE_ESTIMATED_PAGES,
    CATALOGUE_MAX_AGE_DAYS,
    CATALOGUE_MAX_PAGES,
    CATALOGUE_PATH,
    CATALOGUE_PUBLISH_EVERY,
)

log = logging.getLogger(__name__)

EMPTY, BUILDING, READY = "empty", "building", "ready"


@dataclass(frozen=True)
class Snapshot:
    """What the charts page needs, captured at one moment."""

    status: str  # EMPTY, BUILDING or READY (READY may also be refreshing in the background)
    shows: list[dict[str, Any]] = field(default_factory=list)
    sorted_ratings: list[float] = field(default_factory=list)
    progress: float = 0.0  # 0-1 while building
    error: str | None = None


class Catalogue:
    def __init__(
        self,
        api: TVMazeClient,
        path: Path = CATALOGUE_PATH,
        *,
        max_age_days: float = CATALOGUE_MAX_AGE_DAYS,
        max_pages: int = CATALOGUE_MAX_PAGES,
        estimated_pages: int = CATALOGUE_ESTIMATED_PAGES,
        publish_every: int = CATALOGUE_PUBLISH_EVERY,
    ) -> None:
        self.api = api
        self.path = Path(path)
        self.max_age_seconds = max_age_days * 86400
        self.max_pages = max_pages
        self.estimated_pages = estimated_pages
        self.publish_every = publish_every
        self._lock = threading.Lock()
        self._snapshot = Snapshot(EMPTY)
        self._building = False
        self._loaded = False

    # ---------------------------------------------------------------- public

    def snapshot(self) -> Snapshot:
        with self._lock:
            return self._snapshot

    def ensure_started(self) -> None:
        """Load from disk if not yet loaded, and start a rebuild when missing or stale."""
        with self._lock:
            if not self._loaded:
                self._loaded = True
                self._load_from_disk()
            needs_build = not self._building and (self._snapshot.status != READY or self._is_stale())
            if needs_build:
                self._building = True
                if self._snapshot.status != READY:
                    self._snapshot = Snapshot(BUILDING)
        if needs_build:
            threading.Thread(target=self._build, name="catalogue-build", daemon=True).start()

    # -------------------------------------------------------------- internals

    def _is_stale(self) -> bool:
        try:
            return time.time() - self.path.stat().st_mtime > self.max_age_seconds
        except OSError:
            return True

    def _load_from_disk(self) -> None:
        """Called with the lock held."""
        try:
            shows = json.loads(self.path.read_text(encoding="utf-8"))["shows"]
        except (OSError, ValueError, KeyError, TypeError):
            return
        if isinstance(shows, list) and shows:
            self._snapshot = self._make_snapshot(READY, shows)
            log.info("Loaded %s shows for the charts from %s", len(shows), self.path)

    @staticmethod
    def _make_snapshot(status: str, shows: list[dict[str, Any]], progress: float = 0.0, error: str | None = None) -> Snapshot:
        ratings = sorted(r for s in shows if (r := svc.rating_of(s)) is not None)
        return Snapshot(status, shows, ratings, progress, error)

    def _publish(self, shows: list[dict[str, Any]], pages_done: int) -> None:
        """Share partial results, unless a complete catalogue is already being shown."""
        with self._lock:
            if self._snapshot.status == READY:
                return
            progress = min(pages_done / self.estimated_pages, 0.99)
            self._snapshot = self._make_snapshot(BUILDING, list(shows), progress)

    def _build(self) -> None:
        shows: list[dict[str, Any]] = []
        error = None
        try:
            for page in range(self.max_pages):
                data = self.api.get_show_index(page)
                if data is None:  # past the last page
                    break
                shows += [entry for show in data if (entry := svc.catalogue_entry(show))]
                if (page + 1) % self.publish_every == 0:
                    self._publish(shows, page + 1)
        except TVMazeError as exc:
            error = str(exc)
            log.warning("Charts catalogue build stopped: %s", exc)
        except Exception:  # noqa: BLE001 - a background thread must never die silently
            error = "Something went wrong building the charts."
            log.exception("Charts catalogue build failed")

        with self._lock:
            self._building = False
            if error is None:
                self._snapshot = self._make_snapshot(READY, shows)
            elif self._snapshot.status != READY:
                # Keep what we have so the page still shows something.
                self._snapshot = self._make_snapshot(READY if shows else EMPTY, shows, error=error)
        if error is None:
            self._save(shows)
            log.info("Charts catalogue built: %s rated shows", len(shows))

    def _save(self, shows: list[dict[str, Any]]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"built": time.time(), "shows": shows}, separators=(",", ":")), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            log.exception("Couldn't save the charts catalogue to %s", self.path)


catalogue = Catalogue(client)
