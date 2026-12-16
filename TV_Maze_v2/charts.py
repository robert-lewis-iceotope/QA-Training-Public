"""Plotly figures for episode ratings.

Colours follow the data-viz reference palette: one blue hue for a single
series, blue + orange for a two-show comparison, and a single-hue blue ramp
for the ratings heatmap. Backgrounds are transparent and text is a mid grey,
so every figure reads on both the dark and the light theme.
"""

from __future__ import annotations

from typing import Any

import plotly.graph_objects as go
from dash import dcc

import services as svc
from config import BLUE_RAMP, GRAPH_CONFIG, GRID, SERIES, TEXT


def _layout(fig: go.Figure, height: int, **extra: Any) -> go.Figure:
    layout: dict[str, Any] = {
        "height": height,
        "margin": {"l": 44, "r": 20, "t": 28, "b": 40},
        "paper_bgcolor": "rgba(0,0,0,0)",
        "plot_bgcolor": "rgba(0,0,0,0)",
        "font": {"family": "Inter, Segoe UI, system-ui, sans-serif", "color": TEXT, "size": 12},
        "hoverlabel": {"bgcolor": "#151821", "bordercolor": "#2c3140", "font": {"color": "#f3f4f7", "size": 13}},
        "showlegend": False,
    }
    layout.update(extra)
    fig.update_layout(**layout)
    return fig


def graph(fig: go.Figure) -> dcc.Graph:
    """A dcc.Graph with an explicit height (Dash 4 graphs otherwise fill 100% of an auto-height parent)."""
    return dcc.Graph(figure=fig, config=GRAPH_CONFIG, style={"height": f"{fig.layout.height or 300}px"})


def _rated(episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aired episodes that have a rating."""
    return [ep for ep in episodes if svc.rating_of(ep) is not None and svc.is_aired(ep)]


def _rated_in_seasons(episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rated, aired episodes that belong to a numbered season (no specials), in order."""
    return [ep for ep in _rated(episodes) if isinstance(ep.get("season"), int)]


def rating_trend(episodes: list[dict[str, Any]]) -> go.Figure | None:
    """Rating of every aired episode in order, with alternating season bands."""
    rated = _rated_in_seasons(episodes)
    if len(rated) < 2:
        return None
    xs = list(range(1, len(rated) + 1))
    ys = [svc.rating_of(ep) for ep in rated]
    names = [[svc.episode_code(ep), ep.get("name") or "Untitled"] for ep in rated]

    fig = go.Figure(
        go.Scatter(
            x=xs,
            y=ys,
            mode="lines+markers",
            line={"color": SERIES[0], "width": 2, "shape": "spline", "smoothing": 0.4},
            marker={"size": 8 if len(rated) <= 120 else 5, "color": SERIES[0]},
            customdata=names,
            hovertemplate="<b>%{customdata[0]}</b> · %{customdata[1]}<br>★ %{y:.1f}<extra></extra>",
        )
    )

    # Season bands with a label at the top of each.
    bounds = _season_bounds(rated)
    label_every = max(1, len(bounds) // 14 + 1)
    for idx, (season, first, last) in enumerate(bounds):
        if idx % 2 == 0:
            fig.add_vrect(x0=first - 0.5, x1=last + 0.5, fillcolor="rgba(141,147,160,0.09)", line_width=0, layer="below")
        if idx % label_every == 0:
            fig.add_annotation(
                x=(first + last) / 2, y=1.0, yref="paper", yanchor="bottom",
                text=f"S{season}", showarrow=False, font={"size": 11, "color": TEXT},
            )

    avg = sum(ys) / len(ys)
    fig.add_hline(
        y=avg, line={"color": TEXT, "width": 1, "dash": "dot"},
        annotation_text=f"avg {avg:.1f}", annotation_position="bottom right",
        annotation_font={"size": 11, "color": TEXT},
    )
    low, high = min(ys), max(ys)
    _layout(
        fig, 300,
        xaxis={"title": "Episode", "showgrid": False, "zeroline": False, "range": [0.5, len(rated) + 0.5]},
        yaxis={"title": "Rating", "gridcolor": GRID, "zeroline": False, "range": [max(0, low - 0.4), min(10, high + 0.3)]},
        hovermode="closest",
    )
    return fig


def _season_bounds(episodes: list[dict[str, Any]]) -> list[tuple[int, int, int]]:
    """``(season, first x, last x)`` for each run of episodes, x counted from 1."""
    bounds: list[tuple[int, int, int]] = []
    for x, ep in enumerate(episodes, start=1):
        if bounds and bounds[-1][0] == ep["season"]:
            bounds[-1] = (ep["season"], bounds[-1][1], x)
        else:
            bounds.append((ep["season"], x, x))
    return bounds


def rating_heatmap(episodes: list[dict[str, Any]]) -> go.Figure | None:
    """Season × episode grid of ratings. Skipped for very long seasons."""
    grouped = svc.group_by_season(_rated(episodes))
    if not grouped:
        return None
    max_eps = max(max((ep.get("number") or 0) for ep in eps) for eps in grouped.values())
    if max_eps == 0 or max_eps > 40 or len(grouped) > 40:
        return None

    seasons = list(grouped)
    columns = list(range(1, max_eps + 1))
    z: list[list[float | None]] = []
    text: list[list[str]] = []
    for season in seasons:
        by_number = {ep.get("number"): ep for ep in grouped[season]}
        z.append([svc.rating_of(by_number[n]) if n in by_number else None for n in columns])
        text.append([(by_number[n].get("name") or "Untitled") if n in by_number else "" for n in columns])

    values = [v for row in z for v in row if v is not None]
    fig = go.Figure(
        go.Heatmap(
            z=z,
            x=columns,
            y=[f"S{s}" for s in seasons],
            customdata=text,
            colorscale=BLUE_RAMP,
            zmin=min(values),
            zmax=max(values),
            xgap=2,
            ygap=2,
            texttemplate="%{z:.1f}" if max_eps <= 26 else "",
            textfont={"size": 11},
            hovertemplate="<b>%{y} E%{x}</b> · %{customdata}<br>★ %{z:.1f}<extra></extra>",
            colorbar={"thickness": 10, "outlinewidth": 0, "tickfont": {"color": TEXT}, "title": {"text": "★", "side": "top"}},
            hoverongaps=False,
        )
    )
    _layout(
        fig, max(180, 46 + 30 * len(seasons)),
        xaxis={"title": "Episode", "side": "bottom", "showgrid": False, "dtick": 1 if max_eps <= 26 else 5, "zeroline": False},
        yaxis={"autorange": "reversed", "showgrid": False, "zeroline": False},
    )
    return fig


def compare_trend(a: dict[str, Any], b: dict[str, Any]) -> go.Figure | None:
    """Episode ratings of two shows on one axis, numbered from their first episode."""
    fig = go.Figure()
    plotted = 0
    for color, show in zip(SERIES, (a, b)):
        rated = _rated_in_seasons(svc.embedded(show, "episodes") or [])
        if not rated:
            continue
        plotted += 1
        xs = list(range(1, len(rated) + 1))
        fig.add_trace(
            go.Scatter(
                x=xs, y=[svc.rating_of(ep) for ep in rated], name=show.get("name"),
                mode="lines", line={"color": color, "width": 2},
                customdata=[[svc.episode_code(ep), ep.get("name") or ""] for ep in rated],
                hovertemplate=f"<b>{show.get('name')}</b><br>%{{customdata[0]}} · %{{customdata[1]}}<br>★ %{{y:.1f}}<extra></extra>",
            )
        )
        fig.add_annotation(
            x=xs[-1], y=svc.rating_of(rated[-1]), text=show.get("name"), showarrow=False,
            xanchor="left", xshift=6, font={"size": 12, "color": TEXT},
        )
    if not plotted:
        return None
    _layout(
        fig, 320,
        showlegend=True,
        legend={"orientation": "h", "y": 1.12, "x": 0, "font": {"color": TEXT}},
        margin={"l": 44, "r": 120, "t": 40, "b": 40},
        xaxis={"title": "Episode number", "showgrid": False, "zeroline": False},
        yaxis={"title": "Rating", "gridcolor": GRID, "zeroline": False},
        hovermode="closest",
    )
    return fig
