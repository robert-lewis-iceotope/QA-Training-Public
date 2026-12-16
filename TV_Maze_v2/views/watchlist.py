"""Watchlist (/watchlist): saved shows grouped by when they next air."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from dash import dcc, html

import components as ui
import services as svc
from services import Show
from views.common import Page, fetch_summaries

SOON = timedelta(days=7)


def watchlist_page(watchlist: list[dict[str, Any]]) -> Page:
    if not watchlist:
        return "Watchlist", html.Div(
            [
                ui.empty_state(
                    "Your watchlist is empty",
                    "Add shows with the + button and they'll appear here with a live countdown to the next episode. Saved in this browser.",
                    [dcc.Link("Discover shows", href="/", className="btn btn-primary"), dcc.Link("What's on tonight", href="/tonight", className="btn btn-ghost")],
                    icon="♡",
                )
            ],
            className="page",
        )

    summaries = fetch_summaries([int(i["id"]) for i in watchlist])
    now = datetime.now(timezone.utc)
    soon: list[Show] = []
    later: list[Show] = []
    none: list[Show] = []
    for item in watchlist:
        show = summaries.get(int(item["id"])) or svc.stored_show(item)
        when = svc.next_air_time(show)
        if not svc.embedded(show, "nextepisode"):
            none.append(show)
        elif when - now <= SOON:
            soon.append(show)
        else:
            later.append(show)

    export = html.Button(
        "⤓ Add upcoming to calendar (.ics)",
        id={"type": "export", "kind": "wl-ics", "id": 0},
        n_clicks=0,
        className="btn btn-primary",
        disabled=not (soon or later),
    )
    head = ui.page_head("Saved in this browser", "Your watchlist", f"{len(watchlist)} shows · {len(soon)} airing this week", action=export)
    return "Watchlist", html.Div(
        [
            head,
            _group("Airing this week", "Soon", soon),
            _group("Coming later", "Scheduled", later),
            _group("No upcoming episodes", "Finished or on a break", none),
            ui.tvmaze_credit(),
        ],
        className="page",
    )


def _group(title: str, kicker: str, shows: list[Show]) -> html.Section | None:
    if not shows:
        return None
    ordered = sorted(shows, key=svc.next_air_time)
    return ui.section(title, html.Div([_watch_row(show) for show in ordered], className="watch-list"), kicker)


def _episode_info(label: str, ep: dict[str, Any], name_fallback: str, when: Any) -> html.Div:
    return html.Div(
        [
            html.Div(label, className="stat-label"),
            html.Div([html.Span(svc.episode_code(ep), className="code-pill"), ep.get("name") or name_fallback], className="row-ep"),
            html.Div(when, className="meta-line small"),
        ],
        className="watch-next",
    )


def _watch_row(show: Show) -> html.Div:
    upcoming = svc.embedded(show, "nextepisode")
    previous = svc.embedded(show, "previousepisode")
    if upcoming:
        info = _episode_info("Next episode", upcoming, "TBA", [html.Span(svc.format_airtime(upcoming)), ui.countdown(upcoming)])
    elif previous:
        label = "Final episode" if show.get("status") == "Ended" else "Last aired"
        info = _episode_info(label, previous, "", svc.format_date(previous.get("airdate")))
    else:
        info = html.Div("No episode information", className="muted watch-next")
    href = ui.show_href(show["id"])
    return html.Div(
        [
            dcc.Link(ui.poster(show, "medium", "thumb thumb-lg"), href=href),
            html.Div(
                [
                    dcc.Link(show.get("name") or "Untitled", href=href, className="row-title"),
                    html.Div(
                        [
                            ui.status_pill(show.get("status")),
                            html.Span(svc.network_name(show)) if svc.network(show) else None,
                            ui.rating_badge(svc.rating_of(show)) if show.get("rating") else None,
                        ],
                        className="meta-line small",
                    ),
                ],
                className="row-copy",
            ),
            info,
            ui.watch_button(show["id"], True),
        ],
        className="watch-row",
    )
