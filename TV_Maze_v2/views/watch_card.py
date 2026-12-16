"""The where-to-watch card on the show page's Overview tab."""

from __future__ import annotations

from typing import Any

from dash import dcc, html

import components as ui
import services as svc
from config import WATCH_REGION, WATCH_REGION_LABEL
from services import Show
from watch import DISABLED, OK, UNAVAILABLE, UNMATCHED, tmdb

STATUS_NOTES = {
    OK: f"Not available to stream, rent or buy in {WATCH_REGION_LABEL} right now.",
    UNMATCHED: f"No streaming info for {WATCH_REGION_LABEL} for this show yet.",
    UNAVAILABLE: f"Couldn't load services in {WATCH_REGION_LABEL} right now. Try again later.",
}


def where_to_watch_slot(show: Show) -> Any:
    """Where-to-watch card for the Overview aside.

    With TMDB enabled the card is filled in by a separate callback
    (``callbacks.where_to_watch``), so a slow TMDB never delays the page itself.
    """
    if not tmdb.enabled:
        return where_to_watch_card(show, (DISABLED, {}))
    placeholder = html.Div(
        [
            html.H3("Where to watch", className="aside-title"),
            html.P(f"Checking services in {WATCH_REGION_LABEL}…", className="avail-note muted"),
        ],
        className="aside-card avail-card is-loading",
    )
    return html.Div(
        [dcc.Store(id="avail-show", data=show.get("id")), html.Div(placeholder, id="avail-slot")],
        className="avail-slot",
    )


def where_to_watch_card(show: Show, lookup: tuple[str, dict[str, Any]] | None = None) -> Any:
    """Streaming, free, rental and purchase options in the configured region.

    ``lookup`` is ``tmdb.lookup(show, WATCH_REGION)``; it is fetched when omitted.
    Returns None when there is nothing to show.
    """
    status, providers = lookup if lookup is not None else tmdb.lookup(show, WATCH_REGION)
    watch = svc.where_to_watch(show, status, providers)
    original, link = watch["original"], watch["link"]
    if status == DISABLED and not original:
        return None

    groups = [
        html.Div(
            [html.Div(label, className="avail-label"), html.Div([_provider(p, link) for p in items], className="avail-row")],
            className="avail-group",
        )
        for label, items in watch["groups"]
    ]
    status_note = html.P(STATUS_NOTES[status], className="avail-note") if not groups and status in STATUS_NOTES else None
    credit = (
        html.P(
            ["Data from ", ui.external_link("JustWatch", link or "https://www.justwatch.com/"), " via ", ui.external_link("TMDB", "https://www.themoviedb.org/")],
            className="avail-credit",
        )
        if status == OK
        else None
    )
    return html.Div(
        [
            html.Div(
                [
                    html.H3("Where to watch", className="aside-title"),
                    ui.external_link("All options ↗", link, "text-link") if link else None,
                ],
                className="aside-head",
            ),
            html.Div(f"In {WATCH_REGION_LABEL}", className="avail-region") if status != DISABLED else None,
            *groups,
            status_note,
            _original_row(original, first=status == DISABLED) if original else None,
            credit,
        ],
        className="aside-card avail-card",
    )


def _provider(p: dict[str, Any], link: str | None) -> Any:
    """A provider logo and name; a link to all options when TMDB gave one."""
    if p["logo"]:
        logo = html.Img(src=p["logo"], alt="", className="avail-logo")
    else:
        logo = html.Span(p["name"][:1], className="avail-logo avail-logo-blank", **{"aria-hidden": "true"})
    children = [logo, html.Span(p["name"], className="avail-name")]
    if link:
        return ui.external_link(children, link, "avail-provider", title=f"{p['name']}: see options")
    return html.Span(children, className="avail-provider", title=p["name"])


def _original_row(original: dict[str, Any], first: bool) -> html.P:
    """The service that made the show, from TVmaze's webChannel."""
    url = original["url"] if isinstance(original["url"], str) and original["url"].startswith(("https://", "http://")) else None
    name = ui.external_link([original["name"], " ↗"], url, "text-link") if url else html.Strong(original["name"])
    where = f" · {original['country']}" if original["country"] else ""
    return html.P(
        ["Original streaming home: ", name, html.Span(where, className="muted")],
        className="avail-original" + (" is-first" if first else ""),
    )
