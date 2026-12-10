"""ShowScout Dash web application."""

from __future__ import annotations

import json
from typing import Any

from dash import ALL, Dash, Input, Output, State, callback_context, dcc, html

from .client import TVMazeClient, TVMazeError
from .utils import clean_html, format_date, format_local_airtime


client = TVMazeClient()

app = Dash(__name__, assets_folder="assets", suppress_callback_exceptions=True)
app.title = "ShowScout"


def poster(show: dict[str, Any]) -> html.Div:
    image = show.get("image") or {}
    url = image.get("original") or image.get("medium")
    if url:
        content = html.Img(
            src=url,
            className="poster",
            alt=f"{show.get('name', 'TV show')} poster",
        )
    else:
        content = html.Div("No poster", className="poster poster-placeholder")
    return html.Div(content, className="poster-wrap")


def status_badge(status: str | None) -> html.Span:
    status = status or "Unknown"
    css = "status-running" if status == "Running" else "status-ended" if status == "Ended" else "status-other"
    return html.Span(status, className=f"status-badge {css}")


def search_result_card(result: dict[str, Any]) -> html.Button:
    show = result.get("show") or {}
    image = show.get("image") or {}
    thumb = image.get("medium")
    network = show.get("network") or show.get("webChannel") or {}
    year = (show.get("premiered") or "TBA")[:4]
    score = result.get("score")
    return html.Button(
        [
            html.Div(
                html.Img(src=thumb, alt=f"{show.get('name')} poster", className="result-thumb")
                if thumb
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
                f"{score:.0%}" if isinstance(score, float) else "",
                className="match-score",
            ),
        ],
        id={"type": "show-result", "id": show.get("id")},
        className="result-card",
        type="button",
    )


def episode_card(episode: dict[str, Any]) -> html.Div:
    season = episode.get("season")
    number = episode.get("number")
    label = (
        f"S{season:02d} E{number:02d}"
        if isinstance(season, int) and isinstance(number, int)
        else "Special"
    )
    rating = episode.get("rating") or {}
    air_date = episode.get("airstamp") or episode.get("airdate")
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
                            html.Span(
                                format_local_airtime(episode.get("airstamp"))
                                if episode.get("airstamp")
                                else format_date(episode.get("airdate")),
                                className="episode-date",
                            ),
                        ],
                        className="episode-heading",
                    ),
                    html.P(
                        clean_html(episode.get("summary")) or "No summary available.",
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


def cast_card(item: dict[str, Any]) -> html.Div:
    person = item.get("person") or {}
    character = item.get("character") or {}
    image = person.get("image") or {}
    url = image.get("medium")
    photo = (
        html.Img(
            src=url,
            alt=person.get("name", "Cast member"),
            className="cast-photo",
        )
        if url
        else html.Div("No photo", className="cast-photo cast-placeholder")
    )
    return html.Div(
        [
            html.Div(photo, className="cast-photo-wrap"),
            html.Div(person.get("name", "Unknown"), className="cast-name"),
            html.Div(character.get("name", "Unknown"), className="character-name"),
        ],
        className="cast-card",
    )


app.layout = html.Div(
    [
        dcc.Store(id="profile-data"),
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


@app.callback(
    Output("profile-data", "data", allow_duplicate=True),
    Output("search-results", "children"),
    Input("search-button", "n_clicks"),
    Input("search-input", "n_submit"),
    State("search-input", "value"),
    prevent_initial_call=True,
)
def search_shows(
    _button_clicks: int, _submit_count: int, query: str | None
) -> tuple[dict[str, Any] | None, Any]:
    if not query or not query.strip():
        return None, html.Div("Enter a show name to begin.", className="notice")

    try:
        results = client.search_shows(query.strip())
    except TVMazeError as exc:
        return None, html.Div(str(exc), className="error-notice")

    if not results:
        return None, html.Div(
            [
                html.Div("No shows found", className="notice-title"),
                html.Div(
                    "Check the spelling or try another title.",
                    className="notice-copy",
                ),
            ],
            className="notice",
        )

    if len(results) == 1:
        show_id = (results[0].get("show") or {}).get("id")
        if show_id is not None:
            try:
                profile = client.get_profile(show_id)
                return profile, None
            except TVMazeError as exc:
                return None, html.Div(str(exc), className="error-notice")

    cards = [search_result_card(result) for result in results]
    return None, html.Div(
        [
            html.Div(f"{len(results)} matches", className="matches-heading"),
            html.Div(cards, className="results-grid"),
        ],
        className="results-panel",
    )


@app.callback(
    Output("profile-data", "data", allow_duplicate=True),
    Input({"type": "show-result", "id": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def open_selected_show(_clicks: list[int]) -> dict[str, Any] | None:
    if not callback_context.triggered:
        return None
    trigger = callback_context.triggered[0]["prop_id"].split(".")[0]
    try:
        show_id = json.loads(trigger).get("id")
        return client.get_profile(show_id)
    except (json.JSONDecodeError, TVMazeError, AttributeError):
        return None


@app.callback(
    Output("show-content", "children"),
    Input("profile-data", "data"),
)
def render_profile(profile: dict[str, Any] | None) -> Any:
    if not profile:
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

    embedded = profile.get("_embedded") or {}
    episodes = embedded.get("episodes") or []
    cast = embedded.get("cast") or []

    try:
        seasons = client.get_seasons(profile.get("id"))
    except TVMazeError:
        seasons = []

    network = profile.get("network") or profile.get("webChannel") or {}
    schedule = profile.get("schedule") or {}
    schedule_days = ", ".join(schedule.get("days") or [])
    schedule_time = schedule.get("time") or ""
    airing = (
        f"{schedule_days} at {schedule_time}"
        if schedule_days and schedule_time
        else schedule_days or "Schedule unavailable"
    )

    next_episode = embedded.get("nextepisode")
    episode_label = "Next episode"
    if not next_episode and profile.get("status") == "Ended" and episodes:
        next_episode = episodes[-1]
        episode_label = "Final episode"

    episode_html = html.Div(
        "No episode information available.",
        className="episode-empty",
    )
    if next_episode:
        season = next_episode.get("season")
        number = next_episode.get("number")
        episode_html = html.Div(
            [
                html.Span(episode_label.upper(), className="episode-label"),
                html.H3(
                    next_episode.get("name", "Untitled"),
                    className="next-title",
                ),
                html.Span(
                    f"S{season:02d} E{number:02d}"
                    if isinstance(season, int) and isinstance(number, int)
                    else "Episode",
                    className="next-number",
                ),
                html.Span(
                    format_local_airtime(
                        next_episode.get("airstamp") or next_episode.get("airdate")
                    ),
                    className="next-time",
                ),
            ],
            className="next-episode",
        )

    grouped: dict[int, list[dict[str, Any]]] = {}
    for episode in episodes:
        season_number = episode.get("season")
        if isinstance(season_number, int):
            grouped.setdefault(season_number, []).append(episode)

    season_sections = []
    for season in seasons:
        season_number = season.get("number")
        section_episodes = grouped.get(season_number, [])
        title = f"Season {season_number}" if season_number != 0 else "Specials"
        date_range = (
            f"{format_date(season.get('premiereDate'))} – "
            f"{format_date(season.get('endDate'))}"
        )
        count = season.get("episodeOrder") or len(section_episodes)
        season_sections.append(
            html.Details(
                [
                    html.Summary(
                        [
                            html.Div(
                                [
                                    html.Span(title, className="season-title"),
                                    html.Span(
                                        f"{count} episodes",
                                        className="season-count",
                                    ),
                                ],
                                className="season-heading",
                            ),
                            html.Span(date_range, className="season-dates"),
                            html.Span("⌄", className="season-chevron"),
                        ],
                        className="season-summary",
                    ),
                    html.Div(
                        [episode_card(item) for item in section_episodes]
                        if section_episodes
                        else [html.P("No episodes listed.", className="episode-empty")],
                        className="episode-list",
                    ),
                ],
                className="season",
                open=season_number == 1,
            )
        )

    rating = profile.get("rating") or {}
    rating_value = rating.get("average")
    externals = profile.get("externals") or {}
    tvmaze_url = profile.get("url") or (
        f"https://www.tvmaze.com/shows/{profile.get('id')}"
    )
    imdb_id = externals.get("imdb")

    return html.Div(
        [
            html.Section(
                [
                    poster(profile),
                    html.Div(
                        [
                            html.Div(
                                [
                                    status_badge(profile.get("status")),
                                    html.Span(
                                        " • ".join(profile.get("genres") or []),
                                        className="genres",
                                    ),
                                ],
                                className="status-row",
                            ),
                            html.H1(
                                profile.get("name", "Unknown show"),
                                className="show-title",
                            ),
                            html.Div(
                                [
                                    html.Div(
                                        [
                                            html.Span("★", className="star"),
                                            html.Span(
                                                f"{rating_value:.1f}"
                                                if rating_value is not None
                                                else "Not rated",
                                                className="rating-value",
                                            ),
                                            html.Span("/10", className="rating-outof"),
                                        ],
                                        className="rating",
                                    ),
                                    html.Div(
                                        [
                                            html.Span(
                                                "Runtime", className="fact-label"
                                            ),
                                            html.Span(
                                                f"{profile.get('runtime') or profile.get('averageRuntime') or '—'} min",
                                                className="fact-value",
                                            ),
                                        ],
                                        className="fact",
                                    ),
                                    html.Div(
                                        [
                                            html.Span(
                                                "Language", className="fact-label"
                                            ),
                                            html.Span(
                                                profile.get("language") or "Unknown",
                                                className="fact-value",
                                            ),
                                        ],
                                        className="fact",
                                    ),
                                ],
                                className="facts",
                            ),
                            html.P(
                                clean_html(profile.get("summary"))
                                or "No summary available.",
                                className="summary",
                            ),
                            html.Div(
                                [
                                    html.Div(
                                        [
                                            html.Span(
                                                "NETWORK", className="detail-label"
                                            ),
                                            html.Span(
                                                network.get("name")
                                                or "Unknown network",
                                                className="detail-value",
                                            ),
                                        ],
                                        className="detail",
                                    ),
                                    html.Div(
                                        [
                                            html.Span(
                                                "COUNTRY", className="detail-label"
                                            ),
                                            html.Span(
                                                (
                                                    network.get("country") or {}
                                                ).get("name")
                                                or "Unknown",
                                                className="detail-value",
                                            ),
                                        ],
                                        className="detail",
                                    ),
                                    html.Div(
                                        [
                                            html.Span(
                                                "AIRED", className="detail-label"
                                            ),
                                            html.Span(
                                                f"{format_date(profile.get('premiered'))} – "
                                                f"{format_date(profile.get('ended'))}",
                                                className="detail-value",
                                            ),
                                        ],
                                        className="detail",
                                    ),
                                    html.Div(
                                        [
                                            html.Span(
                                                "SCHEDULE", className="detail-label"
                                            ),
                                            html.Span(
                                                airing, className="detail-value"
                                            ),
                                        ],
                                        className="detail",
                                    ),
                                ],
                                className="detail-grid",
                            ),
                            html.Div(
                                [
                                    html.A(
                                        "Official site ↗",
                                        href=profile.get("officialSite"),
                                        target="_blank",
                                        rel="noreferrer",
                                        className="text-link",
                                    )
                                    if profile.get("officialSite")
                                    else None,
                                    html.A(
                                        "IMDb ↗",
                                        href=f"https://www.imdb.com/title/{imdb_id}",
                                        target="_blank",
                                        rel="noreferrer",
                                        className="text-link",
                                    )
                                    if imdb_id
                                    else None,
                                    html.A(
                                        "View on TVmaze ↗",
                                        href=tvmaze_url,
                                        target="_blank",
                                        rel="noreferrer",
                                        className="text-link",
                                    ),
                                ],
                                className="links",
                            ),
                        ],
                        className="overview-copy",
                    ),
                ],
                className="overview",
            ),
            episode_html,
            html.Section(
                [
                    html.Div(
                        [
                            html.H2("Episode guide", className="section-title"),
                            html.Span(
                                f"{len(episodes)} episodes",
                                className="section-count",
                            ),
                        ],
                        className="section-heading",
                    ),
                    html.Div(season_sections, className="seasons"),
                ],
                className="episodes-section",
            ),
            html.Section(
                [
                    html.Div(
                        [
                            html.H2("Main cast", className="section-title"),
                            html.Span(
                                f"{len(cast)} names",
                                className="section-count",
                            ),
                        ],
                        className="section-heading",
                    ),
                    html.Div(
                        [cast_card(item) for item in cast[:12]],
                        className="cast-grid",
                    ),
                ],
                className="cast-section",
            ),
        ],
        className="profile",
    )


@app.callback(
    Output("profile-data", "data", allow_duplicate=True),
    Input("quick-office", "n_clicks"),
    Input("quick-breaking", "n_clicks"),
    Input("quick-got", "n_clicks"),
    prevent_initial_call=True,
)
def quick_search(
    _office: int, _breaking: int, _got: int
) -> dict[str, Any] | None:
    if not callback_context.triggered:
        return None
    trigger = callback_context.triggered[0]["prop_id"].split(".")[0]
    show_ids = {"quick-office": 526, "quick-breaking": 169, "quick-got": 82}
    show_id = show_ids.get(trigger)
    if show_id is None:
        return None
    try:
        return client.get_profile(show_id)
    except TVMazeError:
        return None


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8051, debug=False)
