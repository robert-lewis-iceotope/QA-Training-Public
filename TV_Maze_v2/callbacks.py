"""Every Dash callback. Importing this module registers them with the app.

Server-side callbacks first (router, search, watchlist, exports, show page
tools), then the small client-side ones (theme, page title, active nav link).
"""

from __future__ import annotations

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import Any
from urllib.parse import parse_qs, quote

from dash import ALL, Input, Output, State, callback, clientside_callback, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate

import components as ui
import services as svc
import views
from catalogue import BUILDING, catalogue
from client import TVMazeError, client
from config import MAX_RECENT, MAX_VIEWED
from layout import NAV_PATHS
from views.rankings import charts_body, clean_params

log = logging.getLogger(__name__)

WATCH_TOGGLE = {"type": "watch-toggle", "id": ALL, "variant": ALL}
DEFAULT_PACE_HOURS = 2


def _clicked() -> bool:
    """True when a pattern-matching input really fired (not a component appearing with n_clicks=0)."""
    return bool(ctx.triggered_id and ctx.triggered[0].get("value"))


# ===================================================================== Router

def _int_or_none(value: str | None) -> int | None:
    return int(value) if value and value.isdigit() else None


@callback(
    Output("page", "children"),
    Output("page-title", "data"),
    Output("recent-searches", "data"),
    Output("recently-viewed", "data"),
    Input("url", "pathname"),
    Input("url", "search"),
    Input("watchlist", "data"),
    State("recent-searches", "data"),
    State("recently-viewed", "data"),
)
def route(pathname: str | None, search: str | None, watchlist: list | None, recent: list | None, viewed: list | None):
    """Render the page for the URL, and update search / view history."""
    path = (pathname or "/").rstrip("/") or "/"
    watchlist_changed = ctx.triggered_id == "watchlist"
    # Watchlist edits only need a re-render on pages that list the watchlist.
    if watchlist_changed and path not in ("/", "/watchlist"):
        raise PreventUpdate

    params = parse_qs((search or "").lstrip("?"))

    def param(name: str, default: str = "") -> str:
        return params.get(name, [default])[0] or default

    watchlist, recent, viewed = watchlist or [], recent or [], viewed or []
    new_recent: Any = no_update
    new_viewed: Any = no_update
    try:
        if path == "/":
            title, page = views.home_page(watchlist, recent, viewed)
        elif path == "/search":
            query = param("q").strip()
            title, page = views.search_page(query, watchlist)
            if query and not watchlist_changed:
                new_recent = svc.remember(recent, query, MAX_RECENT)
        elif match := re.fullmatch(r"/show/(\d+)", path):
            show_id = int(match[1])
            title, page = views.show_page(show_id, param("tab", "overview"), param("season") or None, watchlist)
            show = client.get_show(show_id)  # cached by show_page
            if show:
                new_viewed = svc.remember(viewed, svc.watch_entry(show), MAX_VIEWED, key=lambda v: v.get("id"))
        elif match := re.fullmatch(r"/person/(\d+)", path):
            title, page = views.person_page(int(match[1]), watchlist)
        elif path == "/tonight":
            day = param("day", "0")
            day_offset = int(day) if re.fullmatch(r"-?\d+", day) else 0
            title, page = views.tonight_page(param("country", "GB"), param("mode", "tv"), day_offset, watchlist)
        elif path == "/charts":
            chart = clean_params(param("sort"), param("region"), param("cat"), param("status"), _int_or_none(param("n")))
            title, page = views.charts_page(chart, watchlist)
        elif path == "/watchlist":
            title, page = views.watchlist_page(watchlist)
        elif path == "/compare":
            title, page = views.compare_page(_int_or_none(param("a")), _int_or_none(param("b")), watchlist, viewed)
        else:
            title, page = views.not_found_page()
    except TVMazeError as exc:
        title, page = "Error", ui.error_state(str(exc), f"{pathname or '/'}{search or ''}")
    return page, f"{title} · ShowScout", new_recent, new_viewed


# ===================================================================== Search

@callback(
    Output("url", "href"),
    Output("recent-searches", "data", allow_duplicate=True),
    Input({"type": "search-box", "id": ALL}, "n_submit"),
    Input({"type": "search-go", "id": ALL}, "n_clicks"),
    State({"type": "search-box", "id": ALL}, "value"),
    State({"type": "search-box", "id": ALL}, "id"),
    State("recent-searches", "data"),
    prevent_initial_call=True,
)
def submit_search(_submits, _clicks, values, ids, recent):
    """Go to the results page, or straight to the show for an IMDb link or a single match."""
    if not _clicked():
        raise PreventUpdate
    box = ctx.triggered_id["id"]
    query = next(((v or "").strip() for v, i in zip(values, ids) if i["id"] == box), "")
    if not query:
        raise PreventUpdate

    imdb_id = svc.parse_imdb_id(query)
    if imdb_id:
        try:
            show = client.lookup_imdb(imdb_id)
        except TVMazeError:
            show = None
        if show:
            return f"/show/{show['id']}", no_update

    try:
        results = client.search_shows(query)
    except TVMazeError:
        results = []
    if len(results) == 1 and (results[0].get("show") or {}).get("id"):
        return f"/show/{results[0]['show']['id']}", svc.remember(recent or [], query, MAX_RECENT)
    return f"/search?q={quote(query)}", no_update


# ================================================================== Watchlist

@callback(
    Output("watchlist", "data"),
    Input(WATCH_TOGGLE, "n_clicks"),
    State("watchlist", "data"),
    prevent_initial_call=True,
)
def toggle_watch(_clicks, watchlist):
    """Add or remove the clicked show."""
    if not _clicked():
        raise PreventUpdate
    show_id = int(ctx.triggered_id["id"])
    items = list(watchlist or [])
    if show_id in svc.watched_ids(items):
        return [i for i in items if int(i.get("id") or -1) != show_id]
    placeholder = {"id": show_id, "name": f"Show {show_id}"}
    try:
        show = client.get_show_summary(show_id) or placeholder
    except TVMazeError:
        show = placeholder
    return [svc.watch_entry(show), *items]


@callback(
    Output(WATCH_TOGGLE, "children"),
    Output(WATCH_TOGGLE, "className"),
    Output(WATCH_TOGGLE, "title"),
    Output("wl-count", "children"),
    Input("watchlist", "data"),
    State(WATCH_TOGGLE, "id"),
)
def sync_watch_buttons(watchlist, ids):
    """Keep every watch button on the page, and the nav count, in step with the watchlist."""
    saved = svc.watched_ids(watchlist)
    states = [(int(i["id"]) in saved, i["variant"] == "compact") for i in ids]
    return (
        [ui.watch_label(watched, compact) for watched, compact in states],
        [ui.watch_class(watched, compact) for watched, compact in states],
        ["Remove from watchlist" if watched else "Add to watchlist" for watched, _ in states],
        str(len(saved)) if saved else "",
    )


# ==================================================================== Exports

@callback(
    Output("download", "data"),
    Input({"type": "export", "kind": ALL, "id": ALL}, "n_clicks"),
    State("watchlist", "data"),
    prevent_initial_call=True,
)
def export(_clicks, watchlist):
    """Download a show's episode guide, profile or upcoming episodes, or the watchlist calendar."""
    if not _clicked():
        raise PreventUpdate
    kind, show_id = ctx.triggered_id["kind"], ctx.triggered_id["id"]
    try:
        if kind == "wl-ics":
            return dcc.send_string(svc.build_ics(_watchlist_upcoming(watchlist)), "showscout-watchlist.ics")
        show = client.get_show(int(show_id))
    except TVMazeError:
        raise PreventUpdate
    if not show:
        raise PreventUpdate

    slug = svc.slugify(show.get("name", "show"))
    if kind == "csv":
        return dcc.send_string(svc.episodes_csv(show), f"{slug}-episodes.csv")
    if kind == "md":
        return dcc.send_string(svc.profile_markdown(show), f"{slug}.md")
    if kind == "ics":
        return dcc.send_string(svc.build_ics((show, ep) for ep in svc.upcoming_episodes(show)), f"{slug}-upcoming.ics")
    raise PreventUpdate


def _watchlist_upcoming(watchlist: list | None) -> list[tuple[dict, dict]]:
    pairs = []
    for item in watchlist or []:
        show = client.get_show(int(item["id"]), ("episodes",))
        if show:
            pairs += [(show, ep) for ep in svc.upcoming_episodes(show)]
    return pairs


# ============================================================ Show page tools

@callback(
    Output("avail-slot", "children"),
    Input("avail-show", "data"),
)
def where_to_watch(show_id):
    """Fill the show page's where-to-watch card after the page has rendered."""
    try:
        show = client.get_show(int(show_id))
        return views.where_to_watch_card(show) if show else None
    except Exception:  # noqa: BLE001 - optional card; never surface an error
        log.exception("Where-to-watch card failed for show %s", show_id)
        return None


def _pace_text(hours: int) -> str:
    if hours == 24:
        return "watching non-stop"
    return f"at {hours} hour{'s' if hours != 1 else ''} a day"


@callback(
    Output("binge-result", "children"),
    Input("binge-from", "value"),
    Input("binge-pace", "value"),
    State("binge-runtimes", "data"),
)
def binge(from_season, pace, runtimes):
    """Total watch time from a season onwards, and when you'd finish at a daily pace."""
    pairs = [(int(s), int(r)) for s, r in runtimes or []]
    minutes = svc.binge_minutes(pairs, from_season)
    count = sum(1 for s, _ in pairs if from_season is None or s >= from_season)
    days = svc.days_to_finish(minutes, float(pace or DEFAULT_PACE_HOURS))
    finish = date.today() + timedelta(days=max(days - 1, 0))
    return [
        html.Div([html.Span(svc.format_duration(minutes), className="binge-big"), html.Span(f"across {count} episodes", className="muted")]),
        html.Div(
            [
                html.Span(f"{days} day{'s' if days != 1 else ''}", className="binge-days"),
                html.Span(_pace_text(pace), className="muted"),
                html.Span(["Start today, finish ", html.B(finish.strftime("%a %d %b"))], className="muted"),
            ],
            className="binge-plan",
        ),
    ]


@callback(
    Output("compare-results", "children"),
    Input("compare-search", "value"),
    State("compare-keep", "data"),
    prevent_initial_call=True,
)
def compare_search(query, keep_id):
    if not query or not query.strip():
        return []
    try:
        return views.compare_results(query.strip(), keep_id)
    except TVMazeError as exc:
        return [html.P(str(exc), className="inline-error")]


# ===================================================================== Charts

@callback(
    Output("charts-body", "children"),
    Output("charts-refresh", "disabled"),
    Input("charts-refresh", "n_intervals"),
    State("charts-params", "data"),
    State("watchlist", "data"),
    prevent_initial_call=True,
)
def refresh_charts(_n, params, watchlist):
    """Re-rank while the catalogue is still being built; stop polling once it's ready."""
    snap = catalogue.snapshot()
    return charts_body(params, watchlist or [], snap), snap.status != BUILDING


@callback(
    Output({"type": "chart-eps", "id": ALL}, "children"),
    Input("charts-ids", "data"),
    State({"type": "chart-eps", "id": ALL}, "id"),
)
def chart_episodes(shown, slot_ids):
    """Episode count and binge time for the shows on screen (TVmaze's index doesn't include them)."""
    runtimes = {int(sid): runtime for sid, runtime in shown or []}

    def count(show_id: int) -> tuple[int, int | None]:
        try:
            return show_id, client.get_episode_count(show_id)
        except TVMazeError:
            return show_id, None

    with ThreadPoolExecutor(max_workers=4) as pool:
        counts = dict(pool.map(count, runtimes))
    labels = []
    for slot in slot_ids:
        episodes = counts.get(int(slot["id"]))
        if not episodes:
            labels.append("")
            continue
        binge = svc.format_duration(episodes * runtimes.get(int(slot["id"]), 0))
        labels.append(f"{episodes:,} episodes" + (f" · {binge} to binge" if binge != "—" else ""))
    return labels


clientside_callback(
    """
    function(n, pool) {
        if (!n || !pool || !pool.length) { return window.dash_clientside.no_update; }
        return '/show/' + pool[Math.floor(Math.random() * pool.length)];
    }
    """,
    Output("url", "href", allow_duplicate=True),
    Input("charts-surprise", "n_clicks"),
    State("charts-pool", "data"),
    prevent_initial_call=True,
)


# ========================================================== Client-side bits

clientside_callback(
    """
    function(n, current) {
        if (!n) { return window.dash_clientside.no_update; }
        var now = document.documentElement.getAttribute('data-theme') || current || 'dark';
        return now === 'light' ? 'dark' : 'light';
    }
    """,
    Output("theme", "data"),
    Input("theme-toggle", "n_clicks"),
    State("theme", "data"),
    prevent_initial_call=True,
)

clientside_callback(
    """
    function(theme) {
        var t = theme || document.documentElement.getAttribute('data-theme') || 'dark';
        document.documentElement.setAttribute('data-theme', t);
        return t === 'light' ? '☾' : '☀';
    }
    """,
    Output("theme-toggle", "children"),
    Input("theme", "data"),
)

clientside_callback(
    "function(title) { if (title) { document.title = title; } return ''; }",
    Output("title-sink", "children"),
    Input("page-title", "data"),
)

clientside_callback(
    """
    function(path) {
        path = path || '/';
        var paths = %s;
        window.scrollTo({top: 0, behavior: 'instant'});
        return Object.keys(paths).map(function(k) {
            var p = paths[k];
            var active = p === '/' ? path === '/' : path.indexOf(p) === 0;
            return 'nav-link' + (active ? ' is-active' : '');
        });
    }
    """ % json.dumps(NAV_PATHS),
    *[Output(f"nav-{key}", "className") for key in NAV_PATHS],
    Input("url", "pathname"),
)
