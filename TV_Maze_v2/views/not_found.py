"""The page for unknown URLs."""

from __future__ import annotations

from dash import dcc

import components as ui
from views.common import Page


def not_found_page() -> Page:
    return "Not found", ui.empty_state(
        "Page not found",
        "That page doesn't exist. Head back to Discover to find something to watch.",
        [dcc.Link("Go to Discover", href="/", className="btn btn-primary")],
        icon="?",
    )
