"""Reusable Dash components and the application page layout."""

from __future__ import annotations

from typing import Any

from dash import dcc, html

from .utils import clean_html, format_date, format_local_airtime


def build_layout() -> html.Div:
    """Create the top-level ShowScout page layout."""
    return html.Div(
        [
            dcc.Store(id="profile-data"),
            dcc.Store(id="cast-explorer-data"),
            html.Nav(
                [
                    html.Div(
                        [
                            html.Div("S", className="brand-mark"),
                            html.Div("ShowScout", className="brand-name"),
                        ],
                        className="brand",
                    ),
                    html.Div(
                        html.Div(
                            [
                                html.Span("⌕", className="search-icon"),
                                dcc.Input(
                                    id="search-input",
                                    type="text",
                                    placeholder="Search for a show...",
                                    n_submit=0,
                                    debounce=True,
                                    className="search-input",
                                ),
                                html.Button(
                                    "Search",
                                    id="search-button",
                                    n_clicks=0,
                                    type="button",
                                    className="search-button",
                                ),
                            ],
                            className="search-shell",
                        ),
                        className="nav-search",
                    ),
                    html.Div("TV", className="tv-badge"),
                ],
                className="topnav",
            ),
            html.Main(
                [
                    html.Div(id="search-results", className="search-results"),
                    html.Div(id="show-content", className="show-content"),
                ],
                className="main",
            ),
            html.Footer(
                [
                    html.Span("© 2026 ShowScout"),
                    html.A(
                        "Data from TVmaze",
                        href="https://www.tvmaze.com/",
                        target="_blank",
                        rel="noreferrer",
                    ),
                    html.Span("CC BY-SA 4.0", className="license"),
                ],
                className="footer",
            ),
        ]
    )


def empty_state() -> html.Div:
    """Render the initial search prompt and example search buttons."""
    return html.Div(
        [
            html.Div("Find your next obsession", className="empty-kicker"),
            html.H1("Search for a TV show", className="empty-title"),
            html.P(
                "Explore summaries, episode guides, cast details and what's airing next.",
                className="empty-copy",
            ),
            html.Div(
                [
                    html.Button(
                        "The Office",
                        id="quick-office",
                        className="quick-chip",
                        type="button",
                    ),
                    html.Button(
                        "Breaking Bad",
                        id="quick-breaking",
                        className="quick-chip",
                        type="button",
                    ),
                    html.Button(
                        "Game of Thrones",
                        id="quick-got",
                        className="quick-chip",
                        type="button",
                    ),
                ],
                className="quick-chips",
            ),
        ],
        className="empty-state",
    )


def poster(show: dict[str, Any]) -> html.Div:
    """Render a show poster with an accessible missing-image fallback."""
    image = show.get("image") or {}
    url = image.get("original") or image.get("medium")
    content = (
        html.Img(
            src=url,
            className="poster",
            alt=f"{show.get('name', 'TV show')} poster",
        )
        if url
        else html.Div("No poster", className="poster poster-placeholder")
    )
    return html.Div(content, className="poster-wrap")


def status_badge(status: str | None) -> html.Span:
    """Render a textual status badge with a status-specific style."""
    label = status or "Unknown"
    if label == "Running":
        style = "status-running"
    elif label == "Ended":
        style = "status-ended"
    else:
        style = "status-other"
    return html.Span(label, className=f"status-badge {style}")


def search_result_card(result: dict[str, Any]) -> html.Button:
    """Render one candidate in the show search results."""
    show = result.get("show") or {}
    image = show.get("image") or {}
    network = show.get("network") or show.get("webChannel") or {}
    score = result.get("score")
    thumbnail = image.get("medium")
    year = (show.get("premiered") or "TBA")[:4]

    return html.Button(
        [
            html.Div(
                html.Img(
                    src=thumbnail,
                    alt=f"{show.get('name', 'TV show')} poster",
                    className="result-thumb",
                )
                if thumbnail
                else html.Div("No image", className="result-thumb no-image"),
                className="result-thumb-wrap",
            ),
            html.Div(
                [
                    html.Span(show.get("name", "Unknown"), className="result-name"),
                    html.Span(
                        f"{year}  ·  {network.get('name', 'Unknown network')}",
                        className="result-meta",
                    ),
                ],
                className="result-copy",
            ),
            html.Span(
                f"{score:.0%}" if isinstance(score, (float, int)) else "",
                className="match-score",
            ),
        ],
        id={"type": "show-result", "id": show.get("id")},
        className="result-card",
        type="button",
    )


def episode_card(episode: dict[str, Any]) -> html.Div:
    """Render an episode row with metadata, rating, and cleaned summary."""
    season = episode.get("season")
    number = episode.get("number")
    label = (
        f"S{season:02d} E{number:02d}"
        if isinstance(season, int) and isinstance(number, int)
        else "Special"
    )
    rating = episode.get("rating") or {}
    air_date = episode.get("airstamp") or episode.get("airdate")

    display_date = (
        format_local_airtime(air_date)
        if episode.get("airstamp")
        else format_date(air_date)
    )
    return html.Div(
        [
            html.Div(label, className="episode-number"),
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(
                                episode.get("name", "Untitled"),
                                className="episode-name",
                            ),
                            html.Span(display_date, className="episode-date"),
                        ],
                        className="episode-heading",
                    ),
                    html.P(
                        clean_html(episode.get("summary"))
                        or "No summary available.",
                        className="episode-summary",
                    ),
                ],
                className="episode-copy",
            ),
            html.Span(
                f"★ {rating['average']:.1f}"
                if rating.get("average") is not None
                else "—",
                className="episode-rating",
            ),
        ],
        className="episode-card",
    )


def cast_card(item: dict[str, Any]) -> html.Button | html.Div:
    """Render a clickable cast member card."""
    person = item.get("person") or {}
    character = item.get("character") or {}
    image = person.get("image") or {}
    person_name = person.get("name", "Unknown")
    photo = (
        html.Img(
            src=image.get("medium"),
            alt=person_name,
            className="cast-photo",
        )
        if image.get("medium")
        else html.Div("No photo", className="cast-photo cast-placeholder")
    )
    children = [
        html.Div(photo, className="cast-photo-wrap"),
        html.Div(person_name, className="cast-name"),
        html.Div(
            character.get("name", "Unknown"),
            className="character-name",
        ),
        html.Span("View other shows ↗", className="cast-card-hint"),
    ]
    person_id = person.get("id")
    if person_id is None:
        return html.Div(children, className="cast-card")
    return html.Button(
        children,
        id={"type": "cast-member", "id": person_id},
        n_clicks=0,
        type="button",
        className="cast-card cast-card-button",
        title=f"See other shows featuring {person_name}",
    )


def cast_credit_card(credit: dict[str, Any]) -> html.Button | None:
    """Render a credited show as a button that opens its profile."""
    show = (credit.get("_embedded") or {}).get("show") or {}
    show_id = show.get("id")
    if show_id is None:
        return None

    image = show.get("image") or {}
    network = show.get("network") or show.get("webChannel") or {}
    year = (show.get("premiered") or "TBA")[:4]
    thumbnail = image.get("medium")
    return html.Button(
        [
            html.Div(
                html.Img(
                    src=thumbnail,
                    alt=f"{show.get('name', 'TV show')} poster",
                    className="credit-poster",
                )
                if thumbnail
                else html.Div("No poster", className="credit-poster no-image"),
                className="credit-poster-wrap",
            ),
            html.Div(
                [
                    html.Span(
                        show.get("name", "Unknown show"),
                        className="credit-show-name",
                    ),
                    html.Span(
                        f"{year} · {network.get('name') or 'Unknown network'}",
                        className="credit-show-meta",
                    ),
                ],
                className="credit-show-copy",
            ),
            html.Span("Open profile ↗", className="credit-open-hint"),
        ],
        id={"type": "show-credit-result", "id": show_id},
        n_clicks=0,
        type="button",
        className="credit-card",
    )


def render_cast_explorer(data: dict[str, Any] | None) -> Any:
    """Render cast-credit results after a person has been selected."""
    if not data:
        return None
    if data.get("error"):
        return html.Div(
            data["error"],
            className="cast-explorer-message error-notice",
        )

    credits = data.get("credits") or []
    if not credits:
        return html.Div(
            "No other TV show credits were found.",
            className="cast-explorer-message",
        )

    cards = [
        card
        for credit in credits
        if (card := cast_credit_card(credit)) is not None
    ]
    return html.Div(
        [
            html.Div(
                [
                    html.H3("Other shows", className="cast-explorer-title"),
                    html.Span(
                        f"Featuring {data.get('person_name')}"
                        if data.get("person_name")
                        else "",
                        className="cast-explorer-person",
                    ),
                    html.Span(
                        f"{len(cards)} credits",
                        className="section-count",
                    ),
                ],
                className="cast-explorer-heading",
            ),
            html.Div(cards, className="credit-grid"),
        ],
        className="cast-explorer",
    )
