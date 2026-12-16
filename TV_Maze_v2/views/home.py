"""Discover (/): search hero, today's spotlight, and rails of shows."""

from __future__ import annotations

from datetime import date
from typing import Any

from dash import dcc, html

import components as ui
import services as svc
from catalogue import READY, catalogue
from client import TVMazeError, client
from config import FEATURED_SEARCHES
from services import Show
from views.common import Page, fetch_summaries

RAIL_SIZE = 18
MAX_RECENT_CHIPS = 6
MAX_VIEWED_CARDS = 14


def home_page(watchlist: list[dict[str, Any]], recent: list[str], viewed: list[dict[str, Any]]) -> Page:
    watched = svc.watched_ids(watchlist)
    today = date.today().isoformat()
    schedule_error: str | None = None
    try:
        tv = svc.schedule_entries(client.get_schedule("GB", today))
        web = svc.schedule_entries(client.get_web_schedule(today))
    except TVMazeError as exc:
        tv, web = [], []
        schedule_error = str(exc)

    popular_tv = svc.popular_shows(tv, RAIL_SIZE)
    popular_web = svc.popular_shows(web, RAIL_SIZE)
    # Spotlight: the most popular show airing today that has artwork.
    spotlight = next((s for s in popular_tv + popular_web if s.get("image")), None)

    blocks: list[Any] = [_hero(recent, spotlight, watched)]
    if watchlist:
        blocks.append(_watchlist_rail(watchlist))
    if schedule_error:
        blocks.append(html.Div(schedule_error, className="inline-error"))
    if popular_tv:
        blocks.append(
            ui.rail(
                "Popular on UK TV today",
                [ui.show_card(s, s["id"] in watched) for s in popular_tv],
                "On tonight",
                dcc.Link("Full schedule →", href="/tonight", className="text-link"),
            )
        )
    if popular_web:
        blocks.append(
            ui.rail(
                "Streaming today",
                [ui.show_card(s, s["id"] in watched) for s in popular_web],
                "New episodes",
                dcc.Link("All streaming →", href="/tonight?mode=web", className="text-link"),
            )
        )
    charts = _charts_rail(watched)
    if charts:
        blocks.append(charts)
    if viewed:
        blocks.append(
            ui.rail(
                "Recently viewed",
                [ui.show_card(svc.stored_show(v), int(v["id"]) in watched, subtitle="") for v in viewed[:MAX_VIEWED_CARDS]],
                "Pick up where you left off",
            )
        )
    blocks.append(ui.tvmaze_credit())
    return "Discover", html.Div(blocks, className="page page-home")


def _charts_rail(watched: set[int]) -> html.Section | None:
    """The all-time top rated shows, once the charts catalogue has loaded."""
    snap = catalogue.snapshot()
    if snap.status != READY:
        return None
    top = svc.rank_chart(snap.shows, "top")[:RAIL_SIZE]
    if not top:
        return None
    return ui.rail(
        "Top rated of all time",
        [ui.show_card(s, s["id"] in watched) for s in top],
        "From the charts",
        dcc.Link("See the charts →", href="/charts", className="text-link"),
    )


def _hero(recent: list[str], spotlight: Show | None, watched: set[int]) -> html.Section:
    backdrop = None
    if spotlight:
        try:
            full = client.get_show(spotlight["id"]) or spotlight
            backdrop = svc.pick_image(svc.embedded(full, "images") or [], "background")
            spotlight = full
        except TVMazeError:
            pass
        backdrop = backdrop or svc.show_image(spotlight)

    if recent:
        chips = [ui.chip(q, ui.search_href(q), "chip chip-recent") for q in recent[:MAX_RECENT_CHIPS]]
    else:
        chips = [ui.chip(q, ui.search_href(q)) for q in FEATURED_SEARCHES]

    search = html.Div(
        [
            html.Div("Find your next obsession", className="kicker"),
            html.H1(["What are we ", html.Span("watching", className="grad-text"), " tonight?"], className="hero-title"),
            ui.search_box("hero", "Search 80,000+ shows, or paste an IMDb link…", "search-xl"),
            html.Div([html.Span("Recent" if recent else "Try", className="chips-label"), *chips], className="chip-row"),
        ],
        className="hero-search",
    )
    inner = [search, _spotlight(spotlight, watched)] if spotlight else [search]
    return html.Section([*ui.backdrop(backdrop), html.Div(inner, className="hero-inner")], className="hero")


def _spotlight(show: Show, watched: set[int]) -> html.Div:
    return html.Div(
        [
            html.Div([html.Span("Spotlight", className="spot-tag"), "Popular on UK TV today"], className="spot-kicker"),
            html.H2(show.get("name"), className="spot-title"),
            html.Div(
                [
                    ui.rating_badge(svc.rating_of(show)),
                    html.Span(svc.year_range(show)),
                    html.Span(svc.network_name(show)),
                    html.Span(" · ".join((show.get("genres") or [])[:3])),
                ],
                className="spot-meta",
            ),
            html.P(svc.clean_html(show.get("summary")), className="spot-summary"),
            html.Div(
                [
                    dcc.Link("View show", href=ui.show_href(show["id"]), className="btn btn-primary"),
                    ui.watch_button(show["id"], show["id"] in watched),
                ],
                className="spot-actions",
            ),
        ],
        className="spotlight",
    )


def _watchlist_rail(watchlist: list[dict[str, Any]]) -> html.Section:
    """Watchlist shows, soonest next episode first."""
    summaries = fetch_summaries([int(i["id"]) for i in watchlist])
    ordered = sorted(watchlist, key=lambda item: svc.next_air_time(summaries.get(int(item["id"]), {})))
    cards = []
    for item in ordered:
        show = summaries.get(int(item["id"])) or svc.stored_show(item)
        upcoming = svc.embedded(show, "nextepisode")
        sub = [svc.episode_code(upcoming), " ", ui.countdown(upcoming)] if upcoming else (show.get("status") or "No upcoming episodes")
        cards.append(ui.show_card(show, True, subtitle="", extra=html.Div(sub, className="card-sub next-line")))
    return ui.rail("Your watchlist", cards, "Up next", dcc.Link("Manage →", href="/watchlist", className="text-link"))
