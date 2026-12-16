"""Helpers shared by more than one page."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from client import TVMazeError, client
from services import Show

Page = tuple[str, Any]
"""What every page builder returns: the browser-tab title and the page layout."""


def fetch_summaries(ids: list[int]) -> dict[int, Show]:
    """Shows with their next and previous episode, fetched in parallel (and cached).

    Shows that fail to load are left out, so callers fall back to stored data.
    """

    def fetch(show_id: int) -> tuple[int, Show | None]:
        try:
            return show_id, client.get_show_summary(show_id)
        except TVMazeError:
            return show_id, None

    with ThreadPoolExecutor(max_workers=4) as pool:
        return {sid: show for sid, show in pool.map(fetch, ids) if show}
