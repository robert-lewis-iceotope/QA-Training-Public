"""TV show profile presentation."""

from __future__ import annotations

from typing import Any

from dash import html

from .client import TVMazeClient, TVMazeError
from .components import cast_card, episode_card, poster, status_badge
from .utils import clean_html, format_date, format_local_airtime


def _next_episode_panel(
    show: dict[str, Any],
    episodes: list[dict[str, Any]],
) -> html.Div:
    embedded = show.get("_embedded") or {}
    next_episode = embedded.get("nextepisode")
    label = "Next episode"
    if not next_episode and show.get("status") == "Ended" and episodes:
        next_episode = episodes[-1]
        label = "Final episode"
    if not next_episode:
        return html.Div(
            "No episode information available.",
            className="episode-empty",
        )

    season = next_episode.get("season")
    number = next_episode.get("number")
    episode_number = (
        f"S{season:02d} E{number:02d}"
        if isinstance(season, int) and isinstance(number, int)
        else "Episode"
    )
    return html.Div(
        [
            html.Span(label.upper(), className="episode-label"),
            html.H3(
                next_episode.get("name", "Untitled"),
                className="next-title",
            ),
            html.Span(episode_number, className="next-number"),
            html.Span(
                format_local_airtime(
                    next_episode.get("airstamp") or next_episode.get("airdate")
                ),
                className="next-time",
            ),
        ],
        className="next-episode",
    )


def _season_sections(
    seasons: list[dict[str, Any]],
    grouped_episodes: dict[int, list[dict[str, Any]]],
) -> list[html.Details]:
    sections = []
    for season in seasons:
        number = season.get("number")
        episodes = grouped_episodes.get(number, [])
        title = f"Season {number}" if number != 0 else "Specials"
        date_range = (
            f"{format_date(season.get('premiereDate'))} – "
            f"{format_date(season.get('endDate'))}"
        )
        count = season.get("episodeOrder") or len(episodes)
        episode_rows = (
            [episode_card(episode) for episode in episodes]
            if episodes
            else [html.P("No episodes listed.", className="episode-empty")]
        )
        sections.append(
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
                    html.Div(episode_rows, className="episode-list"),
                ],
                className="season",
                open=number == 1,
            )
        )
    return sections


def _overview(show: dict[str, Any]) -> html.Section:
    network = show.get("network") or show.get("webChannel") or {}
    schedule = show.get("schedule") or {}
    days = ", ".join(schedule.get("days") or [])
    time = schedule.get("time") or ""
    airing = f"{days} at {time}" if days and time else days or "Schedule unavailable"
    rating = (show.get("rating") or {}).get("average")
    externals = show.get("externals") or {}
    tvmaze_url = show.get("url") or (
        f"https://www.tvmaze.com/shows/{show.get('id')}"
    )
    imdb_id = externals.get("imdb")

    details = [
        ("NETWORK", network.get("name") or "Unknown network"),
        (
            "COUNTRY",
            (network.get("country") or {}).get("name") or "Unknown",
        ),
        (
            "AIRED",
            f"{format_date(show.get('premiered'))} – "
            f"{format_date(show.get('ended'))}",
        ),
        ("SCHEDULE", airing),
    ]
    links = []
    if show.get("officialSite"):
        links.append(
            html.A(
                "Official site ↗",
                href=show["officialSite"],
                target="_blank",
                rel="noreferrer",
                className="text-link",
            )
        )
    if imdb_id:
        links.append(
            html.A(
                "IMDb ↗",
                href=f"https://www.imdb.com/title/{imdb_id}",
                target="_blank",
                rel="noreferrer",
                className="text-link",
            )
        )
    links.append(
        html.A(
            "View on TVmaze ↗",
            href=tvmaze_url,
            target="_blank",
            rel="noreferrer",
            className="text-link",
        )
    )

    return html.Section(
        [
            poster(show),
            html.Div(
                [
                    html.Div(
                        [
                            status_badge(show.get("status")),
                            html.Span(
                                " • ".join(show.get("genres") or []),
                                className="genres",
                            ),
                        ],
                        className="status-row",
                    ),
                    html.H1(
                        show.get("name", "Unknown show"),
                        className="show-title",
                    ),
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Span("★", className="star"),
                                    html.Span(
                                        f"{rating:.1f}"
                                        if rating is not None
                                        else "Not rated",
                                        className="rating-value",
                                    ),
                                    html.Span("/10", className="rating-outof"),
                                ],
                                className="rating",
                            ),
                            html.Div(
                                [
                                    html.Span("Runtime", className="fact-label"),
                                    html.Span(
                                        f"{show.get('runtime') or show.get('averageRuntime') or '—'} min",
                                        className="fact-value",
                                    ),
                                ],
                                className="fact",
                            ),
                            html.Div(
                                [
                                    html.Span("Language", className="fact-label"),
                                    html.Span(
                                        show.get("language") or "Unknown",
                                        className="fact-value",
                                    ),
                                ],
                                className="fact",
                            ),
                        ],
                        className="facts",
                    ),
                    html.P(
                        clean_html(show.get("summary"))
                        or "No summary available.",
                        className="summary",
                    ),
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Span(label, className="detail-label"),
                                    html.Span(value, className="detail-value"),
                                ],
                                className="detail",
                            )
                            for label, value in details
                        ],
                        className="detail-grid",
                    ),
                    html.Div(links, className="links"),
                ],
                className="overview-copy",
            ),
        ],
        className="overview",
    )


def render_profile(
    show: dict[str, Any] | None,
    client: TVMazeClient,
) -> Any:
    """Build the complete show page, including episodes and cast."""
    if show and show.get("_error"):
        return html.Div(show["_error"], className="error-notice")
    if not show:
        from .components import empty_state

        return empty_state()

    embedded = show.get("_embedded") or {}
    episodes = embedded.get("episodes") or []
    cast = embedded.get("cast") or []
    grouped_episodes: dict[int, list[dict[str, Any]]] = {}
    for episode in episodes:
        season_number = episode.get("season")
        if isinstance(season_number, int):
            grouped_episodes.setdefault(season_number, []).append(episode)

    season_error = None
    try:
        seasons = client.get_seasons(show.get("id"))
    except TVMazeError as exc:
        seasons = []
        season_error = str(exc)

    season_content: list[Any] = []
    if season_error:
        season_content.append(
            html.Div(season_error, className="error-notice")
        )
    season_content.extend(_season_sections(seasons, grouped_episodes))

    return html.Div(
        [
            _overview(show),
            _next_episode_panel(show, episodes),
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
                    html.Div(season_content, className="seasons"),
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
                    html.Div(id="cast-explorer"),
                ],
                className="cast-section",
            ),
        ],
        className="profile",
    )
