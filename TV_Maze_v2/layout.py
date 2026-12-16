"""The page shell: HTML template, top bar, main area and footer.

Pages are rendered into ``#page`` by ``callbacks.route``.
"""

from __future__ import annotations

from typing import Any

from dash import dcc, html

import components as ui

# Applies the saved theme before first paint, so there is no flash of the wrong theme.
INDEX_STRING = """<!DOCTYPE html>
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

NAV_PATHS = {"discover": "/", "charts": "/charts", "tonight": "/tonight", "watchlist": "/watchlist", "compare": "/compare"}
"""Top-bar links: key -> path. callbacks.py highlights the active one."""

TMDB_NOTICE = "Where-to-watch data from JustWatch. This product uses the TMDB API but is not endorsed or certified by TMDB."


def _nav_link(label: Any, href: str, key: str) -> dcc.Link:
    return dcc.Link(label, href=href, id=f"nav-{key}", className="nav-link")


def _stores() -> list[Any]:
    """URL, browser storage and hidden outputs used by the callbacks."""
    return [
        dcc.Location(id="url", refresh="callback-nav"),
        dcc.Store(id="watchlist", storage_type="local", data=[]),
        dcc.Store(id="recent-searches", storage_type="local", data=[]),
        dcc.Store(id="recently-viewed", storage_type="local", data=[]),
        dcc.Store(id="theme", storage_type="local"),
        dcc.Store(id="page-title"),
        dcc.Download(id="download"),
        html.Div(id="title-sink", hidden=True),
        html.Div(id="scroll-sink", hidden=True),
    ]


def _topbar() -> html.Header:
    logo = dcc.Link(
        [html.Span("▶", className="logo-mark", **{"aria-hidden": "true"}), html.Span(["Show", html.B("Scout")], className="logo-text")],
        href="/",
        className="logo",
        title="ShowScout home",
    )
    nav = html.Nav(
        [
            _nav_link("Discover", "/", "discover"),
            _nav_link("Charts", "/charts", "charts"),
            _nav_link("Tonight", "/tonight", "tonight"),
            _nav_link(["Watchlist", html.Span(id="wl-count", className="nav-count")], "/watchlist", "watchlist"),
            _nav_link("Compare", "/compare", "compare"),
        ],
        className="nav-links",
        **{"aria-label": "Main"},
    )
    theme = html.Button("☀", id="theme-toggle", n_clicks=0, className="icon-btn", title="Switch light / dark theme", type="button")
    return html.Header(
        html.Div([logo, nav, ui.search_box("nav", "Search shows…", "search-nav"), theme], className="nav-inner"),
        className="topbar",
    )


def _main() -> html.Main:
    spinner = html.Div([html.Div(className="spinner"), html.Div("Loading…", className="spinner-text")], className="spinner-wrap")
    return html.Main(
        dcc.Loading(
            html.Div(id="page"),
            target_components={"page": "children"},
            delay_show=250,
            custom_spinner=spinner,
            overlay_style={"visibility": "visible", "opacity": 0.35, "filter": "blur(2px)"},
            parent_className="loading-shell",
        ),
        id="main",
    )


def _footer(tmdb_enabled: bool) -> html.Footer:
    return html.Footer(
        html.Div(
            [
                html.Span(["Show", html.B("Scout"), " 2"], className="logo-text small"),
                html.Span("Built with Dash · watchlist and history are stored only in this browser."),
                ui.external_link("Data from TVmaze (CC BY-SA 4.0)", "https://www.tvmaze.com/"),
                ui.external_link(TMDB_NOTICE, "https://www.themoviedb.org/") if tmdb_enabled else None,
            ],
            className="footer-inner",
        ),
        className="footer",
    )


def build_layout(tmdb_enabled: bool) -> html.Div:
    return html.Div(
        [
            *_stores(),
            html.A("Skip to content", href="#main", className="skip-link"),
            _topbar(),
            _main(),
            _footer(tmdb_enabled),
        ],
        className="shell",
    )
