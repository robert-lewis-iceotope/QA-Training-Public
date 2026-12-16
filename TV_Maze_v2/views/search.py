"""Search results (/search?q=)."""

from __future__ import annotations

from typing import Any

from dash import dcc, html

import components as ui
import services as svc
from client import client
from config import FEATURED_SEARCHES
from views.common import Page


def search_page(query: str, watchlist: list[dict[str, Any]]) -> Page:
    query = (query or "").strip()
    featured = [ui.chip(q, ui.search_href(q)) for q in FEATURED_SEARCHES]
    if not query:
        return "Search", ui.empty_state(
            "Search for a show",
            "Type a title in the search bar above. Typos are fine — the search is fuzzy.",
            featured,
            icon="⌕",
        )

    results = client.search_shows(query)
    if not results:
        return f"No results for {query}", ui.empty_state(
            f"No shows match “{query}”",
            "Check the spelling, try a shorter title, or paste an IMDb link.",
            featured,
            icon="?",
        )

    watched = svc.watched_ids(watchlist)
    top_score = max((r.get("score") or 0) for r in results) or 1
    cards = [
        _result_card(result.get("show") or {}, (result.get("score") or 0) / top_score, idx == 0, watched)
        for idx, result in enumerate(results)
    ]
    header = ui.page_head("Search results", ["“", query, "”"], f"{len(results)} shows found · sorted by best match")
    return f"“{query}”", html.Div([header, html.Div(cards, className="results-grid"), ui.tvmaze_credit()], className="page")


def _result_card(show: dict[str, Any], match: float, is_top: bool, watched: set[int]) -> html.Article:
    """One search result. ``match`` is the score relative to the best result (0–1)."""
    sid = show.get("id")
    return html.Article(
        [
            dcc.Link(ui.poster(show), href=ui.show_href(sid), className="result-poster"),
            html.Div(
                [
                    html.Div(
                        [ui.status_pill(show.get("status")), html.Span("Top match", className="top-tag") if is_top else None],
                        className="result-tags",
                    ),
                    dcc.Link(html.H3(show.get("name") or "Untitled", className="result-title"), href=ui.show_href(sid)),
                    html.Div(
                        [html.Span(svc.year_range(show)), html.Span(svc.network_name(show)), html.Span(show.get("language") or "")],
                        className="meta-line",
                    ),
                    html.Div([ui.chip(g, class_name="chip chip-sm") for g in (show.get("genres") or [])[:4]], className="chip-row tight"),
                    html.P(svc.clean_html(show.get("summary")) or "No summary available.", className="result-summary"),
                    html.Div(
                        [
                            ui.rating_badge(svc.rating_of(show)),
                            html.Div(
                                [html.Div(className="match-fill", style={"width": f"{match * 100:.0f}%"})],
                                className="match-bar",
                                title=f"Match strength {match:.0%}",
                            ),
                            html.Span(f"{match:.0%} match", className="match-text"),
                            ui.watch_button(sid, sid in watched),
                        ],
                        className="result-foot",
                    ),
                ],
                className="result-body",
            ),
        ],
        className="result-card" + (" is-top" if is_top else ""),
    )
