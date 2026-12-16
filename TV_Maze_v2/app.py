"""ShowScout 2 — a TV show discovery app powered by the TVmaze API.

Run:  python TV_Maze_v2/app.py   then open http://localhost:8052
"""

from __future__ import annotations

import logging
import os
import re
from datetime import date, timedelta
from typing import Any
from urllib.parse import parse_qs, quote

from dash import ALL, Dash, Input, Output, State, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate

import components as ui
import services as svc
import views
from client import TVMazeError, client
from config import FONTS, MAX_RECENT, MAX_VIEWED
from watch import tmdb

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
if not tmdb.enabled:
    logging.getLogger(__name__).info(
        "TMDB_API_KEY is not set: show pages will list only a show's original streaming service. See README."
    )

app = Dash(
    __name__,
    title="ShowScout",
    update_title=None,
    suppress_callback_exceptions=True,
    external_stylesheets=[FONTS],
)

# Apply the saved theme before first paint so there is no flash of the wrong theme.
app.index_string = """<!DOCTYPE html>
<html lang="en">
<head>
{%metas%}
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{%title%}</title>
{%favicon%}
{%css%}
<script>
try {
  var t = JSON.parse(localStorage.getItem('theme') || 'null');
  if (!t) t = matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', t);
} catch (e) { document.documentElement.setAttribute('data-theme', 'dark'); }
</script>
</head>
<body>
{%app_entry%}
<footer>{%config%}{%scripts%}{%renderer%}</footer>
</body>
</html>"""


def nav_link(label: Any, href: str, key: str) -> dcc.Link:
    return dcc.Link(label, href=href, id=f"nav-{key}", className="nav-link")


app.layout = html.Div(
    [
        dcc.Location(id="url", refresh="callback-nav"),
        dcc.Store(id="watchlist", storage_type="local", data=[]),
        dcc.Store(id="recent-searches", storage_type="local", data=[]),
        dcc.Store(id="recently-viewed", storage_type="local", data=[]),
        dcc.Store(id="theme", storage_type="local"),
        dcc.Store(id="page-title"),
        dcc.Download(id="download"),
        html.Div(id="title-sink", hidden=True),
        html.Div(id="scroll-sink", hidden=True),
        html.A("Skip to content", href="#main", className="skip-link"),
        html.Header(
            html.Div(
                [
                    dcc.Link(
                        [html.Span("▶", className="logo-mark", **{"aria-hidden": "true"}), html.Span(["Show", html.B("Scout")], className="logo-text")],
                        href="/",
                        className="logo",
                        title="ShowScout home",
                    ),
                    html.Nav(
                        [
                            nav_link("Discover", "/", "discover"),
                            nav_link("Tonight", "/tonight", "tonight"),
                            nav_link(["Watchlist", html.Span(id="wl-count", className="nav-count")], "/watchlist", "watchlist"),
                            nav_link("Compare", "/compare", "compare"),
                        ],
                        className="nav-links",
                        **{"aria-label": "Main"},
                    ),
                    ui.search_box("nav", "Search shows…", "search-nav"),
                    html.Button("☀", id="theme-toggle", n_clicks=0, className="icon-btn", title="Switch light / dark theme", type="button"),
                ],
                className="nav-inner",
            ),
            className="topbar",
        ),
        html.Main(
            dcc.Loading(
                html.Div(id="page"),
                target_components={"page": "children"},
                delay_show=250,
                custom_spinner=html.Div([html.Div(className="spinner"), html.Div("Loading…", className="spinner-text")], className="spinner-wrap"),
                overlay_style={"visibility": "visible", "opacity": 0.35, "filter": "blur(2px)"},
                parent_className="loading-shell",
            ),
            id="main",
        ),
        html.Footer(
            html.Div(
                [
                    html.Span(["Show", html.B("Scout"), " 2"], className="logo-text small"),
                    html.Span("Built with Dash · watchlist and history are stored only in this browser."),
                    html.A("Data from TVmaze (CC BY-SA 4.0)", href="https://www.tvmaze.com/", target="_blank", rel="noreferrer"),
                    html.A(
                        "Where-to-watch data from JustWatch. This product uses the TMDB API but is not endorsed or certified by TMDB.",
                        href="https://www.themoviedb.org/",
                        target="_blank",
                        rel="noreferrer",
                    ) if tmdb.enabled else None,
                ],
                className="footer-inner",
            ),
            className="footer",
        ),
    ],
    className="shell",
)


# ===================================================================== Router

def _remember(items: list[Any], item: Any, limit: int, key: Any = None) -> list[Any]:
    key = key or (lambda x: x.lower() if isinstance(x, str) else x)
    rest = [i for i in items if key(i) != key(item)]
    return [item, *rest][:limit]


@app.callback(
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
    path = (pathname or "/").rstrip("/") or "/"
    # Watchlist edits only need a re-render on pages that list the watchlist.
    if ctx.triggered_id == "watchlist" and path not in ("/", "/watchlist"):
        raise PreventUpdate

    params = parse_qs((search or "").lstrip("?"))

    def param(name: str, default: str | None = None) -> str | None:
        return params.get(name, [default])[0]

    def as_int(value: str | None) -> int | None:
        return int(value) if value and value.isdigit() else None

    watchlist, recent, viewed = watchlist or [], recent or [], viewed or []
    new_recent: Any = no_update
    new_viewed: Any = no_update
    try:
        if path == "/":
            title, page = views.home_page(watchlist, recent, viewed)
        elif path == "/search":
            query = (param("q") or "").strip()
            title, page = views.search_page(query, watchlist)
            if query and ctx.triggered_id != "watchlist":
                new_recent = _remember(recent, query, MAX_RECENT)
        elif match := re.fullmatch(r"/show/(\d+)", path):
            show_id = int(match[1])
            title, page = views.show_page(show_id, param("tab", "overview") or "overview", param("season"), watchlist)
            show = client.get_show(show_id)
            if show:
                new_viewed = _remember(viewed, views.watch_entry(show), MAX_VIEWED, key=lambda v: v.get("id"))
        elif match := re.fullmatch(r"/person/(\d+)", path):
            title, page = views.person_page(int(match[1]), watchlist)
        elif path == "/tonight":
            day = param("day", "0") or "0"
            title, page = views.tonight_page(param("country", "GB") or "GB", param("mode", "tv") or "tv", int(day) if re.fullmatch(r"-?\d+", day) else 0, watchlist)
        elif path == "/watchlist":
            title, page = views.watchlist_page(watchlist)
        elif path == "/compare":
            title, page = views.compare_page(as_int(param("a")), as_int(param("b")), watchlist, viewed)
        else:
            title, page = views.not_found_page()
    except TVMazeError as exc:
        title, page = "Error", ui.error_state(str(exc), f"{pathname or '/'}{search or ''}")
    return page, f"{title} · ShowScout", new_recent, new_viewed


# ===================================================================== Search

@app.callback(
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
    if not ctx.triggered_id or not ctx.triggered[0].get("value"):
        raise PreventUpdate
    box = ctx.triggered_id["id"]
    query = next(((v or "").strip() for v, i in zip(values, ids) if i["id"] == box), "")
    if not query:
        raise PreventUpdate

    # Paste an IMDb link or id to jump straight to the show.
    imdb_id = svc.parse_imdb_id(query)
    if imdb_id:
        try:
            show = client.lookup_imdb(imdb_id)
        except TVMazeError:
            show = None
        if show:
            return f"/show/{show['id']}", no_update

    # One unambiguous match: open it directly (brief, US1).
    try:
        results = client.search_shows(query)
    except TVMazeError:
        results = []
    if len(results) == 1 and (results[0].get("show") or {}).get("id"):
        return f"/show/{results[0]['show']['id']}", _remember(recent or [], query, MAX_RECENT)
    return f"/search?q={quote(query)}", no_update


# ================================================================== Watchlist

@app.callback(
    Output("watchlist", "data"),
    Input({"type": "watch-toggle", "id": ALL, "variant": ALL}, "n_clicks"),
    State("watchlist", "data"),
    prevent_initial_call=True,
)
def toggle_watch(_clicks, watchlist):
    if not ctx.triggered_id or not ctx.triggered[0].get("value"):
        raise PreventUpdate
    show_id = int(ctx.triggered_id["id"])
    items = list(watchlist or [])
    if any(int(i.get("id", -1)) == show_id for i in items):
        return [i for i in items if int(i.get("id", -1)) != show_id]
    try:
        show = client.get_show_summary(show_id) or {"id": show_id, "name": f"Show {show_id}"}
    except TVMazeError:
        show = {"id": show_id, "name": f"Show {show_id}"}
    return [views.watch_entry(show), *items]


@app.callback(
    Output({"type": "watch-toggle", "id": ALL, "variant": ALL}, "children"),
    Output({"type": "watch-toggle", "id": ALL, "variant": ALL}, "className"),
    Output({"type": "watch-toggle", "id": ALL, "variant": ALL}, "title"),
    Output("wl-count", "children"),
    Input("watchlist", "data"),
    State({"type": "watch-toggle", "id": ALL, "variant": ALL}, "id"),
)
def sync_watch_buttons(watchlist, ids):
    saved = {int(i["id"]) for i in watchlist or [] if i.get("id")}
    states = [(int(i["id"]) in saved, i["variant"] == "compact") for i in ids]
    return (
        [ui.watch_label(w, c) for w, c in states],
        [ui.watch_class(w, c) for w, c in states],
        ["Remove from watchlist" if w else "Add to watchlist" for w, _ in states],
        str(len(saved)) if saved else "",
    )


# ==================================================================== Exports

@app.callback(
    Output("download", "data"),
    Input({"type": "export", "kind": ALL, "id": ALL}, "n_clicks"),
    State("watchlist", "data"),
    prevent_initial_call=True,
)
def export(_clicks, watchlist):
    if not ctx.triggered_id or not ctx.triggered[0].get("value"):
        raise PreventUpdate
    kind, show_id = ctx.triggered_id["kind"], ctx.triggered_id["id"]
    try:
        if kind == "wl-ics":
            items = []
            for item in watchlist or []:
                show = client.get_show(int(item["id"]), ("episodes",))
                if show:
                    items += [(show, ep) for ep in svc.embedded(show, "episodes") or [] if not svc.is_aired(ep)]
            return dcc.send_string(svc.build_ics(items), "showscout-watchlist.ics")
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
        upcoming = [(show, ep) for ep in svc.embedded(show, "episodes") or [] if not svc.is_aired(ep)]
        return dcc.send_string(svc.build_ics(upcoming), f"{slug}-upcoming.ics")
    raise PreventUpdate


# ============================================================= Where to watch

@app.callback(
    Output("avail-slot", "children"),
    Input("avail-show", "data"),
)
def where_to_watch(show_id):
    """Fill the show page's where-to-watch card after the page has rendered."""
    try:
        show = client.get_show(int(show_id))
        return views.where_to_watch_card(show) if show else None
    except Exception:  # noqa: BLE001 - optional card; never surface an error
        logging.getLogger(__name__).exception("Where-to-watch card failed for show %s", show_id)
        return None


# ======================================================== Binge & compare tools

@app.callback(
    Output("binge-result", "children"),
    Input("binge-from", "value"),
    Input("binge-pace", "value"),
    State("binge-runtimes", "data"),
)
def binge(from_season, pace, runtimes):
    pairs = [(int(s), int(r)) for s, r in runtimes or []]
    minutes = svc.binge_minutes(pairs, from_season)
    count = sum(1 for s, _ in pairs if from_season is None or s >= from_season)
    days = svc.days_to_finish(minutes, float(pace or 2))
    finish = date.today() + timedelta(days=max(days - 1, 0))
    return [
        html.Div([html.Span(svc.format_duration(minutes), className="binge-big"), html.Span(f"across {count} episodes", className="muted")]),
        html.Div(
            [
                html.Span(f"{days} day{'s' if days != 1 else ''}", className="binge-days"),
                html.Span(f"at {pace if pace != 24 else 'every'} hour{'s' if pace not in (1, 24) else ''} a day" if pace != 24 else "watching non-stop", className="muted"),
                html.Span(["Start today, finish ", html.B(finish.strftime("%a %d %b"))], className="muted"),
            ],
            className="binge-plan",
        ),
    ]


@app.callback(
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


# ============================================================ Client-side bits

app.clientside_callback(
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

app.clientside_callback(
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

app.clientside_callback(
    "function(title) { if (title) { document.title = title; } return ''; }",
    Output("title-sink", "children"),
    Input("page-title", "data"),
)

app.clientside_callback(
    """
    function(path) {
        path = path || '/';
        var map = {discover: path === '/', tonight: path.indexOf('/tonight') === 0,
                   watchlist: path.indexOf('/watchlist') === 0, compare: path.indexOf('/compare') === 0};
        window.scrollTo({top: 0, behavior: 'instant'});
        return ['discover', 'tonight', 'watchlist', 'compare'].map(function(k) {
            return 'nav-link' + (map[k] ? ' is-active' : '');
        });
    }
    """,
    Output("nav-discover", "className"),
    Output("nav-tonight", "className"),
    Output("nav-watchlist", "className"),
    Output("nav-compare", "className"),
    Input("url", "pathname"),
)


server = app.server

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "8052")), debug=False)
