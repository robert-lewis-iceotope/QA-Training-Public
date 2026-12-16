"""The charts page (/charts): shows ranked by rating, popularity and more, filtered by region and mood.

Built to inspire: a podium for the top three, a reason to watch on every show,
episode counts and binge time filled in after the page renders, and a
"Surprise me" button. Rankings come from ``catalogue.py``; while it is still
being built the page shows partial results and refreshes itself.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from dash import dcc, html

import components as ui
import services as svc
from catalogue import BUILDING, EMPTY, Snapshot, catalogue
from config import (
    CHART_GENRE_CHIPS,
    CHART_MAX_RESULTS,
    CHART_MOODS,
    CHART_PAGE_SIZE,
    CHART_SORTS,
    CHART_STREAMING_REGION,
    CHART_SURPRISE_POOL,
    COUNTRIES,
    COUNTRY_NAMES,
)
from services import Show
from views.common import Page

STATUSES = (("", "Any"), ("Running", "Still running"), ("Ended", "Finished"))
REFRESH_MS = 4000
MEDALS = ("🥇", "🥈", "🥉")


def clean_params(sort: str | None, region: str | None, category: str | None, status: str | None, limit: int | None) -> dict[str, Any]:
    """Valid filter values from the URL; anything unknown falls back to the default."""
    regions = {code for code, _ in COUNTRIES} | {CHART_STREAMING_REGION}
    return {
        "sort": sort if sort in CHART_SORTS else "top",
        "region": region if region in regions else "",
        "cat": category[:40] if category else "",
        "status": status if status in dict(STATUSES) else "",
        "n": max(CHART_PAGE_SIZE, min(CHART_MAX_RESULTS, limit or CHART_PAGE_SIZE)),
    }


def href(params: dict[str, Any], **changes: Any) -> str:
    """The charts URL for ``params`` with ``changes``; changing a filter resets "Show more"."""
    merged = {**params, **changes}
    if "n" not in changes:
        merged["n"] = CHART_PAGE_SIZE
    query = {k: v for k, v in merged.items() if v and not (k == "sort" and v == "top") and not (k == "n" and v == CHART_PAGE_SIZE)}
    return "/charts" + (f"?{urlencode(query)}" if query else "")


def charts_page(params: dict[str, Any], watchlist: list[dict[str, Any]]) -> Page:
    catalogue.ensure_started()
    snap = catalogue.snapshot()
    label = CHART_SORTS[params["sort"]][0]
    sub = (
        f"Ranked from {len(snap.shows):,} rated shows on TVmaze. Pick a mood, a region, and find your next favourite."
        if snap.shows
        else "Every rated show on TVmaze, ranked. Pick a mood, a region, and find your next favourite."
    )
    surprise = html.Button(["🎲 ", "Surprise me"], id="charts-surprise", n_clicks=0, className="btn btn-primary", title="Open a random show from this chart")
    return f"Charts · {label}", html.Div(
        [
            ui.page_head("The charts", "What should I watch next?", sub, action=surprise),
            _controls(params, snap),
            dcc.Store(id="charts-params", data=params),
            dcc.Interval(id="charts-refresh", interval=REFRESH_MS, disabled=snap.status != BUILDING),
            html.Div(charts_body(params, watchlist, snap), id="charts-body"),
            ui.tvmaze_credit(),
        ],
        className="page page-charts",
    )


# =================================================================== controls

def _controls(params: dict[str, Any], snap: Snapshot) -> html.Div:
    def seg(label: str, active: bool, link: str) -> dcc.Link:
        return dcc.Link(label, href=link, className="seg" + (" is-active" if active else ""))

    sorts = html.Div(
        [seg(label, key == params["sort"], href(params, sort=key)) for key, (label, _) in CHART_SORTS.items()],
        className="segmented charts-sorts",
        role="tablist",
    )
    moods = html.Div(
        [
            dcc.Link(
                [html.Span(icon, className="mood-icon", **{"aria-hidden": "true"}), label],
                href=href(params, cat="" if params["cat"] == key else key),
                className="mood-chip" + (" is-active" if params["cat"] == key else ""),
            )
            for key, (label, icon, _) in CHART_MOODS.items()
        ],
        className="mood-row",
    )
    genres = _top_genres(snap.shows)
    genre_chips = html.Div(
        [html.Span("Genre", className="chips-label")]
        + [
            dcc.Link(g, href=href(params, cat="" if params["cat"] == g else g), className="chip chip-sm is-link" + (" chip-shared" if params["cat"] == g else ""))
            for g in genres
        ],
        className="chip-row tight",
    ) if genres else None

    region_options = [("", "Anywhere", "Any region"), (CHART_STREAMING_REGION, "🌐 Streaming", "Global streaming services")]
    region_options += [(code, code, name) for code, name in COUNTRIES]
    regions = html.Div(
        [
            dcc.Link(short, href=href(params, region=code), title=name, className="country-pill" + (" is-active" if code == params["region"] else ""))
            for code, short, name in region_options
        ],
        className="country-pills",
    )
    statuses = html.Div(
        [seg(label, value == params["status"], href(params, status=value)) for value, label in STATUSES],
        className="segmented",
    )
    return html.Div(
        [
            sorts,
            moods,
            genre_chips,
            html.Div([html.Div([html.Div("Region", className="field-label"), regions]), html.Div([html.Div("Status", className="field-label"), statuses])], className="charts-filters"),
        ],
        className="charts-controls",
    )


def _top_genres(shows: list[Show]) -> list[str]:
    counts: dict[str, int] = {}
    for show in shows:
        for genre in show.get("genres") or []:
            counts[genre] = counts.get(genre, 0) + 1
    return sorted(counts, key=lambda g: -counts[g])[:CHART_GENRE_CHIPS]


# ======================================================================= body

def charts_body(params: dict[str, Any], watchlist: list[dict[str, Any]], snap: Snapshot | None = None) -> list[Any]:
    """Everything under the filters; callbacks.refresh_charts re-renders it while the catalogue builds."""
    snap = snap or catalogue.snapshot()
    if snap.status == EMPTY:
        return [ui.empty_state("The charts aren't ready", snap.error or "Getting the charts ready… this page will fill in shortly.", icon="⏳")]

    ranked = svc.rank_chart(snap.shows, params["sort"], params["region"], params["cat"], params["status"])
    blocks: list[Any] = []
    if snap.status == BUILDING:
        blocks.append(_build_banner(snap.progress))
    if not ranked:
        blocks.append(
            ui.empty_state(
                "Nothing matches those filters",
                "Try another region or mood: there's something great out there.",
                [dcc.Link("Clear filters", href=href({"sort": params["sort"]}), className="btn btn-primary")],
                icon="🔍",
            )
        )
        return blocks + [dcc.Store(id="charts-pool", data=[]), dcc.Store(id="charts-ids", data=[])]

    watched = svc.watched_ids(watchlist)
    shown = ranked[: params["n"]]
    blocks.append(html.P([html.Span(CHART_SORTS[params["sort"]][1]), html.Span(f" · {len(ranked):,} shows", className="muted")], className="charts-kicker"))
    podium = shown[:3] if len(shown) >= 3 else []
    if podium:
        blocks.append(html.Div([_podium_card(s, i + 1, snap, watched) for i, s in enumerate(podium)], className="podium"))
    rows = [_chart_row(s, i + 1, snap, watched) for i, s in enumerate(shown) if s not in podium]
    if rows:
        blocks.append(html.Ol(rows, className="chart-list", start=len(podium) + 1))
    if len(ranked) > len(shown) and len(shown) < CHART_MAX_RESULTS:
        blocks.append(html.Div(dcc.Link("Show more ↓", href=href(params, n=params["n"] + CHART_PAGE_SIZE), className="btn btn-ghost"), className="charts-more"))
    blocks += [
        dcc.Store(id="charts-pool", data=[s["id"] for s in ranked[:CHART_SURPRISE_POOL]]),
        dcc.Store(id="charts-ids", data=[[s["id"], svc.show_runtime(s) or 0] for s in shown]),
    ]
    return blocks


def _build_banner(progress: float) -> html.Div:
    return html.Div(
        [
            html.Div(
                [html.Strong("Building the charts"), html.Span(f" · scanning TVmaze's full catalogue, {progress:.0%} done. Results fill in as we go.", className="muted")],
            ),
            html.Div(html.Div(className="progress-fill", style={"width": f"{progress * 100:.0f}%"}), className="progress", role="progressbar", **{"aria-valuenow": f"{progress * 100:.0f}", "aria-valuemin": "0", "aria-valuemax": "100"}),
        ],
        className="build-banner",
    )


def _meta(show: Show) -> list[Any]:
    parts = [svc.year_range(show), svc.network_name(show) if svc.network(show) else None, COUNTRY_NAMES.get(svc.chart_region(show))]
    return [html.Span(p) for p in parts if p]


def _pitches(show: Show, snap: Snapshot) -> html.Div:
    lines = svc.pitch_lines(show, svc.top_share(svc.rating_of(show), snap.sorted_ratings))
    return html.Div([html.Span(["✦ ", line], className="pitch") for line in lines], className="pitches")


def _episodes_slot(show: Show) -> html.Span:
    """Filled in by callbacks.chart_episodes once the page has rendered."""
    return html.Span("Counting episodes…", id={"type": "chart-eps", "id": show["id"]}, className="chart-eps muted")


def _podium_card(show: Show, rank: int, snap: Snapshot, watched: set[int]) -> html.Article:
    link = ui.show_href(show["id"])
    return html.Article(
        [
            html.Div(MEDALS[rank - 1], className="medal", **{"aria-label": f"Number {rank}"}),
            dcc.Link(html.Div([ui.poster(show), ui.rating_badge(svc.rating_of(show), "on-poster")], className="card-media"), href=link),
            html.Div(
                [
                    html.Div(f"#{rank}", className="podium-rank"),
                    dcc.Link(html.H2(show.get("name"), className="podium-title"), href=link),
                    html.Div(_meta(show), className="meta-line small"),
                    _pitches(show, snap),
                    html.P(show.get("summary") or "", className="podium-summary"),
                    html.Div([_episodes_slot(show), ui.watch_button(show["id"], show["id"] in watched)], className="podium-foot"),
                ],
                className="podium-body",
            ),
        ],
        className=f"podium-card podium-{rank}",
    )


def _chart_row(show: Show, rank: int, snap: Snapshot, watched: set[int]) -> html.Li:
    rating = svc.rating_of(show) or 0
    link = ui.show_href(show["id"])
    return html.Li(
        [
            html.Div(str(rank), className="rank-num"),
            dcc.Link(ui.poster(show, "medium", "thumb thumb-lg"), href=link),
            html.Div(
                [
                    dcc.Link(show.get("name"), href=link, className="row-title"),
                    html.Div(_meta(show) + [html.Span(" · ".join(show.get("genres")[:3]))] if show.get("genres") else _meta(show), className="meta-line small"),
                    _pitches(show, snap),
                    html.P(show.get("summary") or "", className="chart-summary"),
                ],
                className="row-copy",
            ),
            html.Div(
                [
                    ui.rating_badge(rating),
                    html.Div(html.Div(className="rating-fill", style={"width": f"{rating * 10:.0f}%"}), className="rating-meter", title=f"{rating:.1f} out of 10"),
                    _episodes_slot(show),
                ],
                className="chart-score",
            ),
            ui.watch_button(show["id"], show["id"] in watched, compact=True),
        ],
        className="chart-row",
    )
