"""Show page (/show/<id>): hero, then one of four tabs (overview, episodes, cast, gallery)."""

from __future__ import annotations

from typing import Any, Callable

from dash import dcc, html

import charts
import components as ui
import services as svc
from client import client
from config import TABS
from services import Episode, Show
from views.common import Page
from views.watch_card import where_to_watch_slot

PACE_OPTIONS = (("1 h", 1), ("2 h", 2), ("4 h", 4), ("8 h", 8), ("24/7", 24))
CREW_PRIORITY = ["Creator", "Developer", "Showrunner", "Executive Producer", "Director", "Writer", "Composer", "Theme Song Performer"]
GALLERY_LABELS = {"background": "Backgrounds", "banner": "Banners", "poster": "Posters", "typography": "Logos", "fanart": "Fan art"}
GALLERY_ORDER = ["background", "poster", "banner", "typography"]
MAX_ASIDE_CAST = 6
MAX_AKAS = 8
MAX_SEASONS_LISTED = 12
MAX_CREW_ROLES = 12
MAX_NAMES_PER_ROLE = 8


def show_page(show_id: int, tab: str, season: str | None, watchlist: list[dict[str, Any]]) -> Page:
    show = client.get_show(show_id)
    if not show:
        return "Not found", ui.not_found_state("Show not found", "TVmaze has no show with that id.")
    tab = tab if tab in dict(TABS) else "overview"

    tab_builders: dict[str, Callable[[], list[Any]]] = {
        "overview": lambda: _overview_tab(show),
        "episodes": lambda: _episodes_tab(show, season),
        "cast": lambda: _cast_tab(show),
        "gallery": lambda: _gallery_tab(show),
    }
    return show.get("name") or "Show", html.Div(
        [
            _hero(show, show_id in svc.watched_ids(watchlist)),
            _tab_nav(show, tab),
            html.Div(tab_builders[tab](), className="tab-body"),
            ui.tvmaze_credit(show.get("url")),
        ],
        className="page page-show",
    )


# ======================================================================= hero

def _hero(show: Show, watched: bool) -> html.Section:
    show_id = show["id"]
    backdrop = svc.pick_image(svc.embedded(show, "images") or [], "background") or svc.show_image(show)
    runtime = svc.show_runtime(show)
    copy = html.Div(
        [
            html.Div(
                [ui.status_pill(show.get("status")), *[ui.chip(g, class_name="chip chip-glass") for g in show.get("genres") or []]],
                className="chip-row tight",
            ),
            html.H1(show.get("name") or "Untitled", className="show-title"),
            html.Div(
                [
                    html.Span(svc.year_range(show)),
                    html.Span(svc.network_name(show)),
                    html.Span(f"{runtime} min") if runtime else None,
                    html.Span(show.get("language")) if show.get("language") else None,
                    html.Span(show.get("type")) if show.get("type") else None,
                ],
                className="meta-line on-dark",
            ),
            html.Div(
                [
                    _score(svc.rating_of(show)),
                    ui.watch_button(show_id, watched),
                    dcc.Link("⇄ Compare", href=ui.compare_href(show_id), className="btn btn-glass"),
                    _export_menu(show),
                ],
                className="hero-actions",
            ),
            _external_links(show),
        ],
        className="hero-copy",
    )
    return html.Section(
        [
            *ui.backdrop(backdrop),
            html.Div(
                [html.Div(ui.poster(show, "original", "poster hero-poster"), className="hero-poster-wrap"), copy],
                className="hero-inner show-hero-inner",
            ),
        ],
        className="hero show-hero",
    )


def _score(rating: float | None) -> html.Div:
    return html.Div(
        [
            html.Span("★", className="big-star"),
            html.Span(f"{rating:.1f}" if rating is not None else "—", className="big-rating"),
            html.Span("/10" if rating is not None else "not rated", className="big-outof"),
        ],
        className="score",
    )


def _export_menu(show: Show) -> html.Details:
    """The Export dropdown; callbacks.export handles the clicks."""
    has_upcoming = any(ep.get("airstamp") for ep in svc.upcoming_episodes(show))

    def item(label: str, kind: str, **props: Any) -> html.Button:
        return html.Button(label, id={"type": "export", "kind": kind, "id": show["id"]}, n_clicks=0, className="menu-item", **props)

    menu = [
        item("Episode guide (.csv)", "csv"),
        item("Show profile (.md)", "md"),
        item("Upcoming episodes (.ics)", "ics", disabled=not has_upcoming),
    ]
    return html.Details(
        [html.Summary("⤓ Export", className="btn btn-glass"), html.Div(menu, className="menu")],
        className="dropdown",
    )


def _external_links(show: Show) -> html.Div:
    imdb = (show.get("externals") or {}).get("imdb")
    return html.Div(
        [
            ui.external_link("Official site ↗", show.get("officialSite")) if show.get("officialSite") else None,
            ui.external_link("IMDb ↗", f"https://www.imdb.com/title/{imdb}") if imdb else None,
            ui.external_link("TVmaze ↗", show.get("url") or f"https://www.tvmaze.com/shows/{show['id']}"),
        ],
        className="ext-links",
    )


def _tab_nav(show: Show, active: str) -> html.Nav:
    counts = {
        "episodes": len(svc.embedded(show, "episodes") or []),
        "cast": len(svc.embedded(show, "cast") or []),
        "gallery": len(svc.embedded(show, "images") or []),
    }
    return html.Nav(
        [
            dcc.Link(
                [label, html.Span(str(counts[key]), className="show-tab-count") if counts.get(key) else None],
                href=ui.show_href(show["id"], key),
                className="show-tab" + (" is-active" if key == active else ""),
            )
            for key, label in TABS
        ],
        className="show-tabs",
        **{"aria-label": "Show sections"},
    )


# =================================================================== overview

def _overview_tab(show: Show) -> list[Any]:
    stats = svc.show_stats(show)
    main = html.Div(
        [
            html.P(svc.clean_html(show.get("summary")) or "No summary available.", className="lead"),
            _stat_tiles(show, stats),
            _headline_card(show),
            _highlights(stats["best"], stats["worst"]),
            _rating_charts(svc.embedded(show, "episodes") or []),
            _binge_calculator(show),
        ],
        className="overview-main",
    )
    return [html.Div([main, _overview_aside(show)], className="overview-grid")]


def _stat_tiles(show: Show, stats: dict[str, Any]) -> html.Div:
    minutes = stats["minutes"]
    return html.Div(
        [
            ui.stat_tile("Seasons", str(stats["seasons"] or "—")),
            ui.stat_tile(
                "Episodes",
                f"{stats['episodes']:,}" if stats["episodes"] else "—",
                f"{stats['aired']:,} aired" if stats["aired"] != stats["episodes"] else None,
            ),
            ui.stat_tile("Binge time", svc.format_duration(minutes), f"≈ {minutes / 60 / 24:.1f} days non-stop" if minutes >= 1440 else None),
            ui.stat_tile("Avg episode", f"★ {stats['avg_episode_rating']:.1f}" if stats["avg_episode_rating"] else "—"),
            ui.stat_tile("Years on air", str(stats["years"] or "—"), svc.year_range(show)),
        ],
        className="stat-grid",
    )


def _headline_card(show: Show) -> html.Div | None:
    """The next episode (or the final / latest one) with a countdown."""
    label, episode = svc.headline_episode(show)
    if not episode:
        return None
    future = not svc.is_aired(episode)
    image = svc.show_image(episode)
    return html.Div(
        [
            html.Div(
                [
                    html.Div(label, className="kicker"),
                    html.H3(episode.get("name") or "Untitled", className="next-title"),
                    html.Div(
                        [html.Span(svc.episode_code(episode), className="code-pill"), html.Span(svc.format_airtime(episode)), html.Span("your local time", className="muted")],
                        className="meta-line",
                    ),
                    html.P(svc.clean_html(episode.get("summary")), className="next-summary") if episode.get("summary") else None,
                ],
                className="next-copy",
            ),
            html.Div([html.Div("Airs" if future else "Aired", className="stat-label"), ui.countdown(episode)], className="next-count"),
        ],
        className="next-card" + (" is-future" if future else ""),
        style={"--next-img": f"url('{image}')"} if image else {},
    )


def _highlights(best: Episode | None, worst: Episode | None) -> html.Div | None:
    if not (best and worst) or best is worst:
        return None

    def highlight(label: str, ep: Episode) -> html.Div:
        return html.Div(
            [
                html.Div(label, className="stat-label"),
                html.Div([html.Span(svc.episode_code(ep), className="code-pill"), ep.get("name")], className="hl-name"),
                ui.rating_badge(svc.rating_of(ep)),
            ],
            className="highlight",
        )

    return html.Div([highlight("Highest rated", best), highlight("Lowest rated", worst)], className="highlights")


def _rating_charts(episodes: list[Episode]) -> html.Section | None:
    trend = charts.rating_trend(episodes)
    if not trend:
        return None
    heat = charts.rating_heatmap(episodes)
    return ui.section(
        "Episode ratings",
        html.Div(
            [
                html.Div(charts.graph(trend), className="chart-card"),
                html.Div([html.Div("Ratings by season and episode", className="chart-title"), charts.graph(heat)], className="chart-card") if heat else None,
            ],
            className="chart-stack",
        ),
        "How the show holds up",
    )


def _binge_calculator(show: Show) -> html.Section | None:
    """Inputs for callbacks.binge, which fills in #binge-result."""
    runtimes = [
        [ep["season"], svc.episode_runtime(ep, show)]
        for ep in svc.embedded(show, "episodes") or []
        if isinstance(ep.get("season"), int) and svc.is_aired(ep)
    ]
    if not runtimes:
        return None
    seasons = sorted({s for s, _ in runtimes})

    def field(label: str, control: Any) -> html.Div:
        return html.Div([html.Div(label, className="field-label"), control], className="field")

    return ui.section(
        "Binge calculator",
        html.Div(
            [
                dcc.Store(id="binge-runtimes", data=runtimes),
                field(
                    "Start from",
                    dcc.RadioItems(
                        id="binge-from",
                        options=[{"label": f"S{s}", "value": s} for s in seasons],
                        value=seasons[0],
                        inline=True,
                        className="pill-radio",
                    ),
                ),
                field(
                    "Hours per day",
                    dcc.RadioItems(
                        id="binge-pace",
                        options=[{"label": label, "value": value} for label, value in PACE_OPTIONS],
                        value=2,
                        inline=True,
                        className="pill-radio",
                    ),
                ),
                html.Div(id="binge-result", className="binge-result"),
            ],
            className="binge-card",
        ),
        "Plan your weekend",
    )


def _ended_text(show: Show) -> str:
    status = show.get("status")
    if status == "Ended":
        return svc.format_date(show.get("ended"), fallback="—")
    return "Still running" if status == "Running" else "—"


def _seasons_text(seasons: list[dict[str, Any]]) -> str:
    if not seasons:
        return "—"
    listed = ", ".join(f"S{s.get('number')}" for s in seasons[:MAX_SEASONS_LISTED])
    return listed + ("…" if len(seasons) > MAX_SEASONS_LISTED else "")


def _overview_aside(show: Show) -> html.Aside:
    cast = svc.embedded(show, "cast") or []
    network = svc.network(show)
    details = [
        ("Network", svc.network_name(show)),
        ("Country", svc.network_country(show)),
        ("Schedule", svc.schedule_text(show)),
        ("Premiered", svc.format_date(show.get("premiered"))),
        ("Ended", _ended_text(show)),
        ("Language", show.get("language") or "Unknown"),
        ("Type", show.get("type") or "Unknown"),
        ("Seasons", _seasons_text(svc.embedded(show, "seasons") or [])),
    ]
    aka_names = sorted({a.get("name") for a in svc.embedded(show, "akas") or [] if a.get("name") and a.get("name") != show.get("name")})[:MAX_AKAS]

    def card(children: list[Any]) -> html.Div:
        return html.Div(children, className="aside-card")

    return html.Aside(
        [
            where_to_watch_slot(show),
            card([html.H3("Details", className="aside-title"), html.Dl([item for k, v in details for item in (html.Dt(k), html.Dd(v))], className="details")]),
            card(
                [
                    html.Div(
                        [html.H3("Top cast", className="aside-title"), dcc.Link("All →", href=ui.show_href(show["id"], "cast"), className="text-link")],
                        className="aside-head",
                    ),
                    html.Div([_mini_person(c) for c in cast[:MAX_ASIDE_CAST]], className="mini-cast"),
                ]
            ) if cast else None,
            card(
                [html.H3("Also known as", className="aside-title"), html.Div([ui.chip(n, class_name="chip chip-sm") for n in aka_names], className="chip-row tight")]
            ) if aka_names else None,
            card(
                [html.H3("Broadcaster", className="aside-title"), ui.external_link([network.get("name"), " ↗"], network.get("officialSite"), "text-link")]
            ) if network.get("officialSite") else None,
        ],
        className="overview-aside",
    )


def _mini_person(credit: dict[str, Any]) -> dcc.Link:
    person = credit.get("person") or {}
    character = credit.get("character") or {}
    return dcc.Link(
        [
            ui.poster(person, "medium", "avatar"),
            html.Div([html.Div(person.get("name"), className="mini-name"), html.Div(character.get("name"), className="mini-role")]),
        ],
        href=f"/person/{person.get('id')}",
        className="mini-person",
    )


# =================================================================== episodes

def _default_season(show: Show, grouped: dict[int, list[Episode]]) -> int:
    """First season for ended shows, else the season of the next / latest episode."""
    if show.get("status") == "Ended":
        return next(iter(grouped))
    _, headline = svc.headline_episode(show)
    season = (headline or {}).get("season")
    return season if season in grouped else list(grouped)[-1]


def _selected_season(show: Show, grouped: dict[int, list[Episode]], season_param: str | None) -> int:
    try:
        season = int(season_param or "")
    except ValueError:
        season = None
    return season if season in grouped else _default_season(show, grouped)


def _episodes_tab(show: Show, season_param: str | None) -> list[Any]:
    episodes = svc.embedded(show, "episodes") or []
    grouped = svc.group_by_season(episodes)
    if not grouped:
        return [ui.empty_state("No episodes listed", "TVmaze hasn't published an episode guide for this show yet.")]

    show_all = season_param == "all"
    selected = None if show_all else _selected_season(show, grouped, season_param)

    def pill(label: str, value: Any, active: bool) -> dcc.Link:
        return dcc.Link(label, href=f"/show/{show['id']}?tab=episodes&season={value}", className="season-pill" + (" is-active" if active else ""))

    pills = [pill(f"S{s}", s, s == selected) for s in grouped] + [pill("All", "all", show_all)]
    visible = episodes if show_all else grouped[selected]
    return [
        html.Div(pills, className="season-pills", role="tablist"),
        _episodes_head(show, selected, visible),
        html.Div([_episode_card(ep, show) for ep in visible], className="episode-list", id="episode-list"),
        html.P("No episodes match that filter.", className="filter-empty", id="filter-empty"),
    ]


def _episodes_head(show: Show, season: int | None, visible: list[Episode]) -> html.Div:
    """Title, totals and the filter box. ``season`` is None for the All view."""
    meta = next((s for s in svc.embedded(show, "seasons") or [] if s.get("number") == season), {}) if season is not None else {}
    rated = [r for r in map(svc.rating_of, visible) if r is not None]
    dates = f"{svc.format_date(meta.get('premiereDate'), fallback='TBA')} – {svc.format_date(meta.get('endDate'), fallback='TBA')}"
    return html.Div(
        [
            html.Div(
                [
                    html.H2("All episodes" if season is None else f"Season {season}", className="section-title"),
                    html.Div(
                        [
                            html.Span(f"{len(visible)} episodes"),
                            html.Span(dates) if meta else None,
                            html.Span(f"avg ★ {sum(rated) / len(rated):.1f}") if rated else None,
                            html.Span(svc.format_duration(sum(svc.episode_runtime(e, show) for e in visible))),
                        ],
                        className="meta-line",
                    ),
                ],
            ),
            html.Label(
                [
                    html.Span("⌕", className="search-glyph"),
                    dcc.Input(id="episode-filter", type="search", placeholder="Filter episodes…", className="filter-input", autoComplete="off"),
                ],
                className="filter-box",
                title="Filter episodes by title or summary",
            ),
        ],
        className="episodes-head",
    )


def _episode_card(ep: Episode, show: Show) -> html.Article:
    aired = svc.is_aired(ep)
    still = svc.show_image(ep, "medium")
    summary = svc.clean_html(ep.get("summary"))
    runtime = svc.episode_runtime(ep, show)
    code = svc.episode_code(ep)
    return html.Article(
        [
            html.Div(
                [html.Img(src=still, alt="", className="still") if still else html.Div(code, className="still still-fallback")],
                className="still-wrap",
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(code, className="code-pill"),
                            html.Span("Upcoming", className="soon-tag") if not aired else None,
                            html.Span(svc.format_date(ep.get("airdate"), fallback="TBA"), className="muted"),
                            html.Span(f"{runtime} min", className="muted") if runtime else None,
                        ],
                        className="ep-meta",
                    ),
                    html.H3(ep.get("name") or "Untitled", className="ep-title"),
                    html.P(summary or ("No summary available." if aired else "Summary not yet available."), className="ep-summary"),
                ],
                className="ep-body",
            ),
            ui.rating_badge(svc.rating_of(ep), "ep-rating"),
        ],
        className="episode-card" + ("" if aired else " is-upcoming"),
        # assets/app.js filters on this text.
        **{"data-search": f"{ep.get('name') or ''} {summary} {code}".lower()},
    )


# ============================================================== cast & crew

def _cast_tab(show: Show) -> list[Any]:
    cast = svc.embedded(show, "cast") or []
    crew = svc.embedded(show, "crew") or []
    if cast:
        cards = html.Div([_person_card(credit) for credit in cast], className="person-grid")
        blocks: list[Any] = [ui.section("Main cast", cards, f"{len(cast)} people · select anyone to see their other shows")]
    else:
        blocks = [ui.empty_state("No cast listed", "TVmaze has no cast information for this show.")]
    if crew:
        blocks.append(_crew_section(crew))
    return blocks


def _person_card(credit: dict[str, Any]) -> dcc.Link:
    person = credit.get("person") or {}
    character = credit.get("character") or {}
    return dcc.Link(
        [
            html.Div(ui.poster(person, "medium", "person-photo"), className="person-media"),
            html.Div(person.get("name") or "Unknown", className="person-name"),
            html.Div(["as ", character.get("name") or "Unknown"], className="person-role"),
            html.Span("Voice", className="voice-tag") if credit.get("voice") else None,
        ],
        href=f"/person/{person.get('id')}",
        className="person-card",
    )


def _crew_section(crew: list[dict[str, Any]]) -> html.Section:
    """Crew grouped by role, most important roles first."""
    by_role: dict[str, list[str]] = {}
    for credit in crew:
        name = (credit.get("person") or {}).get("name")
        role = credit.get("type") or "Crew"
        if name and name not in by_role.setdefault(role, []):
            by_role[role].append(name)
    order = sorted(by_role, key=lambda r: (CREW_PRIORITY.index(r) if r in CREW_PRIORITY else len(CREW_PRIORITY), r))

    def row(role: str, names: list[str]) -> html.Div:
        more = f" +{len(names) - MAX_NAMES_PER_ROLE} more" if len(names) > MAX_NAMES_PER_ROLE else ""
        return html.Div(
            [html.Div(role, className="crew-role"), html.Div(", ".join(names[:MAX_NAMES_PER_ROLE]) + more, className="crew-names")],
            className="crew-row",
        )

    rows = [row(role, by_role[role]) for role in order[:MAX_CREW_ROLES]]
    return ui.section("Key crew", html.Div(rows, className="crew-list"), "Behind the camera")


# ==================================================================== gallery

def _gallery_tab(show: Show) -> list[Any]:
    images = svc.embedded(show, "images") or []
    if not images:
        return [ui.empty_state("No images yet", "TVmaze has no artwork for this show.")]
    groups: dict[str, list[dict[str, Any]]] = {}
    for img in images:
        groups.setdefault(img.get("type") or "other", []).append(img)

    blocks = []
    for kind in sorted(groups, key=lambda k: GALLERY_ORDER.index(k) if k in GALLERY_ORDER else len(GALLERY_ORDER)):
        tiles = [tile for img in groups[kind] if (tile := _gallery_tile(img, kind, show.get("name")))]
        if tiles:
            blocks.append(ui.section(GALLERY_LABELS.get(kind, kind.title()), html.Div(tiles, className=f"gallery-grid grid-{kind}"), f"{len(tiles)} images"))
    return blocks


def _gallery_tile(img: dict[str, Any], kind: str, show_name: str | None) -> html.A | None:
    res = img.get("resolutions") or {}
    original = (res.get("original") or {}).get("url")
    thumb = (res.get("medium") or res.get("original") or {}).get("url")
    if not thumb:
        return None
    return ui.external_link(
        html.Img(src=thumb, alt=f"{show_name} {kind}", className="gallery-img"),
        original or thumb,
        f"gallery-tile tile-{kind}",
        title="Open full size",
    )
