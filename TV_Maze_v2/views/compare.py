"""Compare (/compare?a=&b=): pick two shows, then a head-to-head table and ratings chart."""

from __future__ import annotations

from typing import Any

from dash import dcc, html

import charts
import components as ui
import services as svc
from client import client
from services import Show
from views.common import Page

NO_WINNER = ["", ""]


def compare_page(a_id: int | None, b_id: int | None, watchlist: list[dict[str, Any]], viewed: list[dict[str, Any]]) -> Page:
    a = client.get_show(a_id) if a_id else None
    b = client.get_show(b_id) if b_id else None
    head = ui.page_head("Head to head", "Compare shows", "Pick two shows to compare ratings, length and how they hold up episode by episode.")
    if not (a and b):
        return "Compare", html.Div([head, _picker(a or b, (watchlist or []) + (viewed or []))], className="page")

    trend = charts.compare_trend(a, b)
    return f"{a.get('name')} vs {b.get('name')}", html.Div(
        [
            head,
            html.Div([dcc.Link("⇄ Swap sides", href=ui.compare_href(b["id"], a["id"]), className="btn btn-ghost")], className="toolbar"),
            _table(a, b),
            ui.section("Episode ratings, side by side", html.Div(charts.graph(trend), className="chart-card"), "Trajectory") if trend else None,
            ui.tvmaze_credit(),
        ],
        className="page",
    )


def compare_results(query: str, keep_id: int | None) -> list[Any]:
    """Search results to pick the other show from (callbacks.compare_search)."""
    cards = []
    for result in client.search_shows(query):
        show = result.get("show") or {}
        sid = show.get("id")
        if not sid or sid == keep_id:
            continue
        cards.append(
            dcc.Link(
                [ui.poster(show, "medium", "thumb"), html.Span([show.get("name"), html.Span(f" {svc.year_range(show)}", className="muted")])],
                href=ui.compare_href(keep_id, sid),
                className="pick-card",
            )
        )
    return cards or [html.P("No shows match that search.", className="muted")]


# ===================================================================== picker

def _picker(keep: Show | None, stored: list[dict[str, Any]]) -> html.Div:
    """Choose a show: search, or pick from the watchlist and history. ``keep`` is show A, if chosen."""
    keep_id = keep.get("id") if keep else None
    suggestions = []
    seen: set[int] = set()
    for item in stored:
        sid = int(item["id"])
        if sid == keep_id or sid in seen:
            continue
        seen.add(sid)
        suggestions.append(
            dcc.Link([ui.poster(svc.stored_show(item), "medium", "thumb"), html.Span(item.get("name"))], href=ui.compare_href(keep_id, sid), className="pick-card")
        )
    return html.Div(
        [
            html.Div(
                [ui.poster(keep, "medium", "thumb thumb-lg"), html.Div([html.Div("Show A", className="stat-label"), html.Div(keep.get("name"), className="row-title")])],
                className="picked",
            ) if keep else None,
            html.H2(f"Choose a show to compare with {keep.get('name')}" if keep else "Choose the first show", className="section-title"),
            html.Div(
                [
                    html.Span("⌕", className="search-glyph"),
                    dcc.Input(id="compare-search", type="search", placeholder="Search for a show and press Enter…", debounce=True, className="search-input", autoComplete="off", autoFocus=True),
                    dcc.Store(id="compare-keep", data=keep_id),
                ],
                className="search-box search-xl",
            ),
            html.Div(id="compare-results", className="pick-grid"),
            html.Div(
                [html.Div("From your watchlist and history", className="stat-label"), html.Div(suggestions, className="pick-grid")],
                className="suggest",
            ) if suggestions else None,
        ],
        className="compare-picker",
    )


# ====================================================================== table

def _winner(values: list[float | None]) -> list[str]:
    """CSS classes marking the higher of two values (none on a tie or missing value)."""
    if None in values or values[0] == values[1]:
        return NO_WINNER
    return ["is-win", ""] if values[0] > values[1] else ["", "is-win"]


def _best_episode(stats: dict[str, Any]) -> Any:
    best = stats["best"]
    if not best:
        return "—"
    return html.Span([html.Span(svc.episode_code(best), className="code-pill"), best.get("name"), " ", ui.rating_badge(svc.rating_of(best))])


def _table(a: Show, b: Show) -> html.Div:
    shows = [a, b]
    stats = [svc.show_stats(s) for s in shows]
    ratings = [svc.rating_of(s) for s in shows]
    avg_eps = [st["avg_episode_rating"] for st in stats]
    shared = set(a.get("genres") or []) & set(b.get("genres") or [])

    def genres(show: Show) -> html.Div:
        chips = [ui.chip(g, class_name="chip chip-sm" + (" chip-shared" if g in shared else "")) for g in show.get("genres") or []]
        return html.Div(chips or "—", className="chip-row tight")

    rows: list[tuple[str, list[Any], list[str]]] = [
        ("TVmaze rating", [ui.rating_badge(r) for r in ratings], _winner(ratings)),
        ("Avg episode rating", [f"★ {v:.2f}" if v else "—" for v in avg_eps], _winner(avg_eps)),
        ("Status", [ui.status_pill(s.get("status")) for s in shows], NO_WINNER),
        ("On air", [svc.year_range(s) for s in shows], NO_WINNER),
        ("Seasons", [str(st["seasons"]) for st in stats], NO_WINNER),
        ("Episodes", [f"{st['episodes']:,}" for st in stats], NO_WINNER),
        ("Binge time", [svc.format_duration(st["minutes"]) for st in stats], NO_WINNER),
        ("Episode length", [f"{svc.show_runtime(s) or '—'} min" for s in shows], NO_WINNER),
        ("Network", [svc.network_name(s) for s in shows], NO_WINNER),
        ("Genres", [genres(s) for s in shows], NO_WINNER),
        ("Best episode", [_best_episode(st) for st in stats], NO_WINNER),
    ]

    header = [html.Div(className="cmp-label")]
    for idx, show in enumerate(shows):
        href = ui.show_href(show["id"])
        header.append(
            html.Div(
                [
                    dcc.Link(ui.poster(show, "medium", "cmp-poster"), href=href),
                    dcc.Link(show.get("name"), href=href, className="row-title"),
                    dcc.Link("Change", href=ui.compare_href(shows[1 - idx]["id"]), className="text-link small"),
                ],
                className=f"cmp-head cmp-{'ab'[idx]}",
            )
        )
    return html.Div(
        [html.Div(header, className="cmp-row cmp-header")]
        + [
            html.Div([html.Div(label, className="cmp-label")] + [html.Div(v, className=f"cmp-cell {w}") for v, w in zip(values, wins)], className="cmp-row")
            for label, values, wins in rows
        ],
        className="cmp-table",
    )
