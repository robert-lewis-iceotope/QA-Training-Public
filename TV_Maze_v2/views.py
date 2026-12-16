"""Page builders. Each returns ``(title, children)`` for the router."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

from dash import dcc, html

import charts
import components as ui
import services as svc
from client import TVMazeError, client
from config import COUNTRIES, COUNTRY_NAMES, FEATURED_SEARCHES, TABS, WATCH_REGION, WATCH_REGION_LABEL
from watch import DISABLED, OK, UNAVAILABLE, UNMATCHED, tmdb

Page = tuple[str, Any]


def _watched_ids(watchlist: list[dict[str, Any]] | None) -> set[int]:
    return {int(item["id"]) for item in watchlist or [] if item.get("id")}


def watch_entry(show: dict[str, Any]) -> dict[str, Any]:
    """The small record stored in the browser for watchlist / recently viewed."""
    return {"id": show.get("id"), "name": show.get("name"), "image": svc.show_image(show, "medium")}


def _fetch_summaries(ids: list[int]) -> dict[int, dict[str, Any]]:
    """Watchlist shows with next/previous episode, fetched in parallel (cached)."""
    def fetch(show_id: int) -> tuple[int, dict[str, Any] | None]:
        try:
            return show_id, client.get_show_summary(show_id)
        except TVMazeError:
            return show_id, None

    with ThreadPoolExecutor(max_workers=4) as pool:
        return {sid: show for sid, show in pool.map(fetch, ids) if show}


def _stored_show(item: dict[str, Any]) -> dict[str, Any]:
    """Turn a stored watchlist record back into a minimal show dict for cards."""
    return {"id": item.get("id"), "name": item.get("name"), "image": {"medium": item.get("image")} if item.get("image") else None}


# =================================================================== Discover

def home_page(watchlist: list[dict[str, Any]], recent: list[str], viewed: list[dict[str, Any]]) -> Page:
    watched = _watched_ids(watchlist)
    today = date.today().isoformat()
    try:
        tv = svc.schedule_entries(client.get_schedule("GB", today))
        web = svc.schedule_entries(client.get_web_schedule(today))
    except TVMazeError as exc:
        tv, web = [], []
        schedule_error: str | None = str(exc)
    else:
        schedule_error = None

    popular_tv = svc.popular_shows(tv, 18)
    popular_web = svc.popular_shows(web, 18)

    # Spotlight: the most popular show airing today that has artwork.
    spotlight = next((s for s in popular_tv + popular_web if s.get("image")), None)
    backdrop = None
    if spotlight:
        try:
            full = client.get_show(spotlight["id"]) or spotlight
            backdrop = svc.pick_image(svc.embedded(full, "images") or [], "background")
            spotlight = full
        except TVMazeError:
            pass
        backdrop = backdrop or svc.show_image(spotlight)

    chips = [ui.chip(q, f"/search?q={quote(q)}", "chip chip-recent") for q in (recent or [])[:6]]
    if not chips:
        chips = [ui.chip(q, f"/search?q={quote(q)}") for q in FEATURED_SEARCHES]

    hero_children: list[Any] = [
        html.Div(
            [
                html.Div("Find your next obsession", className="kicker"),
                html.H1(["What are we ", html.Span("watching", className="grad-text"), " tonight?"], className="hero-title"),
                ui.search_box("hero", "Search 80,000+ shows, or paste an IMDb link…", "search-xl"),
                html.Div(
                    [html.Span("Recent" if recent else "Try", className="chips-label"), *chips],
                    className="chip-row",
                ),
            ],
            className="hero-search",
        )
    ]
    if spotlight:
        hero_children.append(
            html.Div(
                [
                    html.Div([html.Span("Spotlight", className="spot-tag"), "Popular on UK TV today"], className="spot-kicker"),
                    html.H2(spotlight.get("name"), className="spot-title"),
                    html.Div(
                        [
                            ui.rating_badge(svc.rating_of(spotlight)),
                            html.Span(svc.year_range(spotlight)),
                            html.Span(svc.network_name(spotlight)),
                            html.Span(" · ".join((spotlight.get("genres") or [])[:3])),
                        ],
                        className="spot-meta",
                    ),
                    html.P(svc.clean_html(spotlight.get("summary")), className="spot-summary"),
                    html.Div(
                        [
                            dcc.Link("View show", href=ui.show_href(spotlight["id"]), className="btn btn-primary"),
                            ui.watch_button(spotlight["id"], spotlight["id"] in watched),
                        ],
                        className="spot-actions",
                    ),
                ],
                className="spotlight",
            )
        )

    hero = html.Section(
        [
            html.Div(className="hero-bg", style={"backgroundImage": f"url('{backdrop}')"} if backdrop else {}),
            html.Div(className="hero-shade"),
            html.Div(hero_children, className="hero-inner"),
        ],
        className="hero",
    )

    blocks: list[Any] = [hero]

    if watchlist:
        summaries = _fetch_summaries([int(i["id"]) for i in watchlist])
        cards = []
        ordered = sorted(
            watchlist,
            key=lambda i: (svc.episode_datetime(svc.embedded(summaries.get(int(i["id"]), {}), "nextepisode") or {}) or datetime.max.replace(tzinfo=timezone.utc)),
        )
        for item in ordered:
            show = summaries.get(int(item["id"])) or _stored_show(item)
            upcoming = svc.embedded(show, "nextepisode")
            sub = [svc.episode_code(upcoming), " ", ui.countdown(upcoming)] if upcoming else (show.get("status") or "No upcoming episodes")
            cards.append(ui.show_card(show, True, subtitle="", extra=html.Div(sub, className="card-sub next-line")))
        blocks.append(ui.rail("Your watchlist", cards, "Up next", dcc.Link("Manage →", href="/watchlist", className="text-link")))

    if schedule_error:
        blocks.append(html.Div(schedule_error, className="inline-error"))
    if popular_tv:
        blocks.append(
            ui.rail(
                "Popular on UK TV today",
                [ui.show_card(s, s["id"] in watched) for s in popular_tv],
                "On tonight",
                dcc.Link("Full schedule →", href="/tonight", className="text-link"),
            )
        )
    if popular_web:
        blocks.append(
            ui.rail(
                "Streaming today",
                [ui.show_card(s, s["id"] in watched) for s in popular_web],
                "New episodes",
                dcc.Link("All streaming →", href="/tonight?mode=web", className="text-link"),
            )
        )
    if viewed:
        blocks.append(
            ui.rail(
                "Recently viewed",
                [ui.show_card(_stored_show(v), int(v["id"]) in watched, subtitle="") for v in viewed[:14]],
                "Pick up where you left off",
            )
        )
    blocks.append(ui.tvmaze_credit())
    return "Discover", html.Div(blocks, className="page page-home")


# ===================================================================== Search

def search_page(query: str, watchlist: list[dict[str, Any]]) -> Page:
    watched = _watched_ids(watchlist)
    query = (query or "").strip()
    if not query:
        return "Search", ui.empty_state(
            "Search for a show",
            "Type a title in the search bar above. Typos are fine — the search is fuzzy.",
            [ui.chip(q, f"/search?q={quote(q)}") for q in FEATURED_SEARCHES],
            icon="⌕",
        )

    results = client.search_shows(query)
    if not results:
        return f"No results for {query}", ui.empty_state(
            f"No shows match “{query}”",
            "Check the spelling, try a shorter title, or paste an IMDb link.",
            [ui.chip(q, f"/search?q={quote(q)}") for q in FEATURED_SEARCHES],
            icon="?",
        )

    top_score = max((r.get("score") or 0) for r in results) or 1
    cards = []
    for idx, result in enumerate(results):
        show = result.get("show") or {}
        sid = show.get("id")
        match = (result.get("score") or 0) / top_score
        cards.append(
            html.Article(
                [
                    dcc.Link(ui.poster(show), href=ui.show_href(sid), className="result-poster"),
                    html.Div(
                        [
                            html.Div(
                                [ui.status_pill(show.get("status")), html.Span("Top match", className="top-tag") if idx == 0 else None],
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
                className="result-card" + (" is-top" if idx == 0 else ""),
            )
        )
    header = html.Div(
        [
            html.Div("Search results", className="kicker"),
            html.H1(["“", query, "”"], className="page-title"),
            html.P(f"{len(results)} shows found · sorted by best match", className="page-sub"),
        ],
        className="page-head",
    )
    return f"“{query}”", html.Div([header, html.Div(cards, className="results-grid"), ui.tvmaze_credit()], className="page")


# ================================================================== Show page


def show_page(show_id: int, tab: str, season: str | None, watchlist: list[dict[str, Any]]) -> Page:
    show = client.get_show(show_id)
    if not show:
        return "Not found", ui.empty_state("Show not found", "TVmaze has no show with that id.", [dcc.Link("Back to Discover", href="/", className="btn btn-primary")])
    tab = tab if tab in dict(TABS) else "overview"
    watched = show_id in _watched_ids(watchlist)
    images = svc.embedded(show, "images") or []
    episodes = svc.embedded(show, "episodes") or []
    cast = svc.embedded(show, "cast") or []

    backdrop = svc.pick_image(images, "background") or svc.show_image(show)
    rating = svc.rating_of(show)
    _, headline = svc.headline_episode(show)
    links = show.get("externals") or {}
    has_upcoming = any(not svc.is_aired(ep) and ep.get("airstamp") for ep in episodes)

    hero = html.Section(
        [
            html.Div(className="hero-bg", style={"backgroundImage": f"url('{backdrop}')"} if backdrop else {}),
            html.Div(className="hero-shade"),
            html.Div(
                [
                    html.Div(ui.poster(show, "original", "poster hero-poster"), className="hero-poster-wrap"),
                    html.Div(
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
                                    html.Span(f"{show.get('averageRuntime') or show.get('runtime')} min") if (show.get("averageRuntime") or show.get("runtime")) else None,
                                    html.Span(show.get("language")) if show.get("language") else None,
                                    html.Span(show.get("type")) if show.get("type") else None,
                                ],
                                className="meta-line on-dark",
                            ),
                            html.Div(
                                [
                                    html.Div(
                                        [
                                            html.Span("★", className="big-star"),
                                            html.Span(f"{rating:.1f}" if rating is not None else "—", className="big-rating"),
                                            html.Span("/10" if rating is not None else "not rated", className="big-outof"),
                                        ],
                                        className="score",
                                    ),
                                    ui.watch_button(show_id, watched),
                                    dcc.Link("⇄ Compare", href=f"/compare?a={show_id}", className="btn btn-glass"),
                                    html.Details(
                                        [
                                            html.Summary("⤓ Export", className="btn btn-glass"),
                                            html.Div(
                                                [
                                                    html.Button("Episode guide (.csv)", id={"type": "export", "kind": "csv", "id": show_id}, n_clicks=0, className="menu-item"),
                                                    html.Button("Show profile (.md)", id={"type": "export", "kind": "md", "id": show_id}, n_clicks=0, className="menu-item"),
                                                    html.Button("Upcoming episodes (.ics)", id={"type": "export", "kind": "ics", "id": show_id}, n_clicks=0, className="menu-item", disabled=not has_upcoming),
                                                ],
                                                className="menu",
                                            ),
                                        ],
                                        className="dropdown",
                                    ),
                                ],
                                className="hero-actions",
                            ),
                            html.Div(
                                [
                                    html.A("Official site ↗", href=show.get("officialSite"), target="_blank", rel="noreferrer") if show.get("officialSite") else None,
                                    html.A("IMDb ↗", href=f"https://www.imdb.com/title/{links['imdb']}", target="_blank", rel="noreferrer") if links.get("imdb") else None,
                                    html.A("TVmaze ↗", href=show.get("url") or f"https://www.tvmaze.com/shows/{show_id}", target="_blank", rel="noreferrer"),
                                ],
                                className="ext-links",
                            ),
                        ],
                        className="hero-copy",
                    ),
                ],
                className="hero-inner show-hero-inner",
            ),
        ],
        className="hero show-hero",
    )

    counts = {"episodes": len(episodes), "cast": len(cast), "gallery": len(images)}
    tabs = html.Nav(
        [
            dcc.Link(
                [label, html.Span(str(counts[key]), className="show-tab-count") if counts.get(key) else None],
                href=ui.show_href(show_id, key),
                className="show-tab" + (" is-active" if key == tab else ""),
            )
            for key, label in TABS
        ],
        className="show-tabs",
        **{"aria-label": "Show sections"},
    )

    if tab == "episodes":
        body = _episodes_tab(show, season)
    elif tab == "cast":
        body = _cast_tab(show)
    elif tab == "gallery":
        body = _gallery_tab(show)
    else:
        body = _overview_tab(show, headline)

    return show.get("name") or "Show", html.Div(
        [hero, tabs, html.Div(body, className="tab-body"), ui.tvmaze_credit(show.get("url"))],
        className="page page-show",
    )


def _overview_tab(show: dict[str, Any], headline: dict[str, Any] | None) -> list[Any]:
    stats = svc.show_stats(show)
    label, _ = svc.headline_episode(show)
    episodes = svc.embedded(show, "episodes") or []
    seasons = svc.embedded(show, "seasons") or []
    cast = svc.embedded(show, "cast") or []
    akas = svc.embedded(show, "akas") or []

    tiles = html.Div(
        [
            ui.stat_tile("Seasons", str(stats["seasons"] or "—")),
            ui.stat_tile("Episodes", f"{stats['episodes']:,}" if stats["episodes"] else "—", f"{stats['aired']:,} aired" if stats["aired"] != stats["episodes"] else None),
            ui.stat_tile("Binge time", svc.format_duration(stats["minutes"]), f"≈ {stats['minutes'] / 60 / 24:.1f} days non-stop" if stats["minutes"] >= 1440 else None),
            ui.stat_tile("Avg episode", f"★ {stats['avg_episode_rating']:.1f}" if stats["avg_episode_rating"] else "—"),
            ui.stat_tile("Years on air", str(stats["years"] or "—"), svc.year_range(show)),
        ],
        className="stat-grid",
    )

    headline_card = None
    if headline:
        future = not svc.is_aired(headline)
        headline_card = html.Div(
            [
                html.Div(
                    [
                        html.Div(label, className="kicker"),
                        html.H3(headline.get("name") or "Untitled", className="next-title"),
                        html.Div([html.Span(svc.episode_code(headline), className="code-pill"), html.Span(svc.format_airtime(headline)), html.Span("your local time", className="muted")], className="meta-line"),
                        html.P(svc.clean_html(headline.get("summary")), className="next-summary") if headline.get("summary") else None,
                    ],
                    className="next-copy",
                ),
                html.Div([html.Div("Airs" if future else "Aired", className="stat-label"), ui.countdown(headline)], className="next-count") ,
            ],
            className="next-card" + (" is-future" if future else ""),
            style={"--next-img": f"url('{svc.show_image(headline)}')"} if svc.show_image(headline) else {},
        )

    best, worst = stats["best"], stats["worst"]
    highlights = None
    if best and worst and best is not worst:
        highlights = html.Div(
            [
                html.Div([html.Div("Highest rated", className="stat-label"), html.Div([html.Span(svc.episode_code(best), className="code-pill"), best.get("name")], className="hl-name"), ui.rating_badge(svc.rating_of(best))], className="highlight"),
                html.Div([html.Div("Lowest rated", className="stat-label"), html.Div([html.Span(svc.episode_code(worst), className="code-pill"), worst.get("name")], className="hl-name"), ui.rating_badge(svc.rating_of(worst))], className="highlight"),
            ],
            className="highlights",
        )

    trend = charts.rating_trend(episodes)
    heat = charts.rating_heatmap(episodes)
    chart_block = None
    if trend:
        chart_block = ui.section(
            "Episode ratings",
            html.Div(
                [
                    html.Div(charts.graph(trend), className="chart-card"),
                    html.Div(
                        [html.Div("Ratings by season and episode", className="chart-title"), charts.graph(heat)],
                        className="chart-card",
                    ) if heat else None,
                ],
                className="chart-stack",
            ),
            "How the show holds up",
        )

    runtimes = [[ep["season"], svc.episode_runtime(ep, show)] for ep in episodes if isinstance(ep.get("season"), int) and svc.is_aired(ep)]
    season_numbers = sorted({s for s, _ in runtimes})
    binge = None
    if runtimes:
        binge = ui.section(
            "Binge calculator",
            html.Div(
                [
                    dcc.Store(id="binge-runtimes", data=runtimes),
                    html.Div(
                        [
                            html.Div("Start from", className="field-label"),
                            dcc.RadioItems(
                                id="binge-from",
                                options=[{"label": f"S{s}", "value": s} for s in season_numbers],
                                value=season_numbers[0],
                                inline=True,
                                className="pill-radio",
                            ),
                        ],
                        className="field",
                    ),
                    html.Div(
                        [
                            html.Div("Hours per day", className="field-label"),
                            dcc.RadioItems(
                                id="binge-pace",
                                options=[{"label": label, "value": value} for label, value in (("1 h", 1), ("2 h", 2), ("4 h", 4), ("8 h", 8), ("24/7", 24))],
                                value=2,
                                inline=True,
                                className="pill-radio",
                            ),
                        ],
                        className="field",
                    ),
                    html.Div(id="binge-result", className="binge-result"),
                ],
                className="binge-card",
            ),
            "Plan your weekend",
        )

    network = svc.network(show)
    details = [
        ("Network", svc.network_name(show)),
        ("Country", svc.network_country(show)),
        ("Schedule", svc.schedule_text(show)),
        ("Premiered", svc.format_date(show.get("premiered"))),
        ("Ended", svc.format_date(show.get("ended"), fallback="—") if show.get("status") == "Ended" else "Still running" if show.get("status") == "Running" else "—"),
        ("Language", show.get("language") or "Unknown"),
        ("Type", show.get("type") or "Unknown"),
        ("Seasons", ", ".join(f"S{s.get('number')}" for s in seasons[:12]) + ("…" if len(seasons) > 12 else "") if seasons else "—"),
    ]
    aka_names = sorted({a.get("name") for a in akas if a.get("name") and a.get("name") != show.get("name")})[:8]

    aside = html.Aside(
        [
            where_to_watch_slot(show),
            html.Div(
                [html.H3("Details", className="aside-title"), html.Dl([item for k, v in details for item in (html.Dt(k), html.Dd(v))], className="details")],
                className="aside-card",
            ),
            html.Div(
                [
                    html.Div([html.H3("Top cast", className="aside-title"), dcc.Link("All →", href=ui.show_href(show["id"], "cast"), className="text-link")], className="aside-head"),
                    html.Div([_mini_person(c) for c in cast[:6]], className="mini-cast"),
                ],
                className="aside-card",
            ) if cast else None,
            html.Div(
                [html.H3("Also known as", className="aside-title"), html.Div([ui.chip(n, class_name="chip chip-sm") for n in aka_names], className="chip-row tight")],
                className="aside-card",
            ) if aka_names else None,
            html.Div(
                [html.H3("Broadcaster", className="aside-title"), html.A([network.get("name"), " ↗"], href=network.get("officialSite"), target="_blank", rel="noreferrer", className="text-link")],
                className="aside-card",
            ) if network.get("officialSite") else None,
        ],
        className="overview-aside",
    )

    main = html.Div(
        [
            html.P(svc.clean_html(show.get("summary")) or "No summary available.", className="lead"),
            tiles,
            headline_card,
            highlights,
            chart_block,
            binge,
        ],
        className="overview-main",
    )
    return [html.Div([main, aside], className="overview-grid")]


def where_to_watch_slot(show: dict[str, Any]) -> Any:
    """Where-to-watch card for the Overview aside.

    With TMDB enabled the card is filled in by a separate callback (see
    ``app.where_to_watch``), so a slow TMDB never delays the page itself.
    """
    if not tmdb.enabled:
        return where_to_watch_card(show, (DISABLED, {}))
    placeholder = html.Div(
        [
            html.H3("Where to watch", className="aside-title"),
            html.P(f"Checking services in {WATCH_REGION_LABEL}…", className="avail-note muted"),
        ],
        className="aside-card avail-card is-loading",
    )
    return html.Div(
        [dcc.Store(id="avail-show", data=show.get("id")), html.Div(placeholder, id="avail-slot")],
        className="avail-slot",
    )


def where_to_watch_card(show: dict[str, Any], lookup: tuple[str, dict[str, Any]] | None = None) -> Any:
    """Streaming, free, rental and purchase options in the configured region.

    ``lookup`` is ``tmdb.lookup(show, WATCH_REGION)``; it is fetched when omitted.
    Returns None when there is nothing to show.
    """
    status, providers = lookup if lookup is not None else tmdb.lookup(show, WATCH_REGION)
    watch = svc.where_to_watch(show, status, providers)
    original = watch["original"]
    if status == DISABLED and not original:
        return None

    link = watch["link"]

    def provider(p: dict[str, Any]) -> Any:
        children = [
            html.Img(src=p["logo"], alt="", className="avail-logo") if p["logo"] else html.Span(p["name"][:1], className="avail-logo avail-logo-blank", **{"aria-hidden": "true"}),
            html.Span(p["name"], className="avail-name"),
        ]
        if link:
            return html.A(children, href=link, target="_blank", rel="noreferrer", className="avail-provider", title=f"{p['name']}: see options")
        return html.Span(children, className="avail-provider", title=p["name"])

    groups = [
        html.Div([html.Div(label, className="avail-label"), html.Div([provider(p) for p in items], className="avail-row")], className="avail-group")
        for label, items in watch["groups"]
    ]

    notes = {
        OK: f"Not available to stream, rent or buy in {WATCH_REGION_LABEL} right now.",
        UNMATCHED: f"No streaming info for {WATCH_REGION_LABEL} for this show yet.",
        UNAVAILABLE: f"Couldn't load services in {WATCH_REGION_LABEL} right now. Try again later.",
    }
    status_note = html.P(notes[status], className="avail-note") if not groups and status in notes else None

    original_row = None
    if original:
        where = f" · {original['country']}" if original["country"] else ""
        url = original["url"] if isinstance(original["url"], str) and original["url"].startswith(("https://", "http://")) else None
        name = html.A([original["name"], " ↗"], href=url, target="_blank", rel="noreferrer", className="text-link") if url else html.Strong(original["name"])
        original_row = html.P(["Original streaming home: ", name, html.Span(where, className="muted")], className="avail-original" + (" is-first" if status == DISABLED else ""))

    credit = None
    if status == OK:
        credit = html.P(
            ["Data from ", html.A("JustWatch", href=link or "https://www.justwatch.com/", target="_blank", rel="noreferrer"), " via ", html.A("TMDB", href="https://www.themoviedb.org/", target="_blank", rel="noreferrer")],
            className="avail-credit",
        )

    return html.Div(
        [
            html.Div(
                [
                    html.H3("Where to watch", className="aside-title"),
                    html.A("All options ↗", href=link, target="_blank", rel="noreferrer", className="text-link") if link else None,
                ],
                className="aside-head",
            ),
            html.Div(f"In {WATCH_REGION_LABEL}", className="avail-region") if status != DISABLED else None,
            *groups,
            status_note,
            original_row,
            credit,
        ],
        className="aside-card avail-card",
    )


def _mini_person(credit: dict[str, Any]) -> Any:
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


def _default_season(show: dict[str, Any], grouped: dict[int, list[dict[str, Any]]]) -> int | None:
    if not grouped:
        return None
    if show.get("status") == "Ended":
        return next(iter(grouped))
    _, headline = svc.headline_episode(show)
    season = (headline or {}).get("season")
    return season if season in grouped else list(grouped)[-1]


def _episodes_tab(show: dict[str, Any], season_param: str | None) -> list[Any]:
    episodes = svc.embedded(show, "episodes") or []
    grouped = svc.group_by_season(episodes)
    if not grouped:
        return [ui.empty_state("No episodes listed", "TVmaze hasn't published an episode guide for this show yet.")]

    show_all = season_param == "all"
    try:
        selected = int(season_param) if season_param and not show_all else _default_season(show, grouped)
    except ValueError:
        selected = _default_season(show, grouped)
    if not show_all and selected not in grouped:
        selected = _default_season(show, grouped)

    pills = [
        dcc.Link(f"S{s}", href=f"/show/{show['id']}?tab=episodes&season={s}", className="season-pill" + (" is-active" if s == selected and not show_all else ""))
        for s in grouped
    ]
    pills.append(dcc.Link("All", href=f"/show/{show['id']}?tab=episodes&season=all", className="season-pill" + (" is-active" if show_all else "")))

    visible = episodes if show_all else grouped[selected]
    season_meta = next((s for s in svc.embedded(show, "seasons") or [] if s.get("number") == selected), {})
    rated = [svc.rating_of(e) for e in visible if svc.rating_of(e) is not None]

    head = html.Div(
        [
            html.Div(
                [
                    html.H2("All episodes" if show_all else f"Season {selected}", className="section-title"),
                    html.Div(
                        [
                            html.Span(f"{len(visible)} episodes"),
                            html.Span(f"{svc.format_date(season_meta.get('premiereDate'), fallback='TBA')} – {svc.format_date(season_meta.get('endDate'), fallback='TBA')}") if season_meta else None,
                            html.Span(f"avg ★ {sum(rated) / len(rated):.1f}") if rated else None,
                            html.Span(svc.format_duration(sum(svc.episode_runtime(e, show) for e in visible))),
                        ],
                        className="meta-line",
                    ),
                ],
            ),
            html.Label(
                [html.Span("⌕", className="search-glyph"), dcc.Input(id="episode-filter", type="search", placeholder="Filter episodes…", className="filter-input", autoComplete="off")],
                className="filter-box",
                title="Filter episodes by title or summary",
            ),
        ],
        className="episodes-head",
    )

    cards = [_episode_card(ep, show) for ep in visible]
    return [
        html.Div(pills, className="season-pills", role="tablist"),
        head,
        html.Div(cards, className="episode-list", id="episode-list"),
        html.P("No episodes match that filter.", className="filter-empty", id="filter-empty"),
    ]


def _episode_card(ep: dict[str, Any], show: dict[str, Any]) -> html.Article:
    aired = svc.is_aired(ep)
    still = svc.show_image(ep, "medium")
    summary = svc.clean_html(ep.get("summary"))
    runtime = svc.episode_runtime(ep, show)
    return html.Article(
        [
            html.Div(
                [html.Img(src=still, alt="", className="still") if still else html.Div(svc.episode_code(ep), className="still still-fallback")],
                className="still-wrap",
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(svc.episode_code(ep), className="code-pill"),
                            html.Span("Upcoming", className="soon-tag") if not aired else None,
                            html.Span(svc.format_date(ep.get("airdate"), fallback="TBA"), className="muted"),
                            html.Span(f"{runtime} min", className="muted") if runtime else None,
                        ],
                        className="ep-meta",
                    ),
                    html.H3(ep.get("name") or "Untitled", className="ep-title"),
                    html.P(summary or ("Summary not yet available." if not aired else "No summary available."), className="ep-summary"),
                ],
                className="ep-body",
            ),
            ui.rating_badge(svc.rating_of(ep), "ep-rating"),
        ],
        className="episode-card" + ("" if aired else " is-upcoming"),
        **{"data-search": f"{ep.get('name') or ''} {summary} {svc.episode_code(ep)}".lower()},
    )


def _cast_tab(show: dict[str, Any]) -> list[Any]:
    cast = svc.embedded(show, "cast") or []
    crew = svc.embedded(show, "crew") or []
    blocks: list[Any] = []
    if cast:
        cards = []
        for credit in cast:
            person = credit.get("person") or {}
            character = credit.get("character") or {}
            cards.append(
                dcc.Link(
                    [
                        html.Div(ui.poster(person, "medium", "person-photo"), className="person-media"),
                        html.Div(person.get("name") or "Unknown", className="person-name"),
                        html.Div(["as ", character.get("name") or "Unknown"], className="person-role"),
                        html.Span("Voice", className="voice-tag") if credit.get("voice") else None,
                    ],
                    href=f"/person/{person.get('id')}",
                    className="person-card",
                )
            )
        blocks.append(ui.section("Main cast", html.Div(cards, className="person-grid"), f"{len(cast)} people · select anyone to see their other shows"))
    else:
        blocks.append(ui.empty_state("No cast listed", "TVmaze has no cast information for this show."))

    if crew:
        priority = ["Creator", "Developer", "Showrunner", "Executive Producer", "Director", "Writer", "Composer", "Theme Song Performer"]
        by_type: dict[str, list[str]] = {}
        for credit in crew:
            name = (credit.get("person") or {}).get("name")
            kind = credit.get("type") or "Crew"
            if name and name not in by_type.setdefault(kind, []):
                by_type[kind].append(name)
        order = sorted(by_type, key=lambda k: (priority.index(k) if k in priority else len(priority), k))
        rows = [
            html.Div([html.Div(kind, className="crew-role"), html.Div(", ".join(names[:8]) + (f" +{len(names) - 8} more" if len(names) > 8 else ""), className="crew-names")], className="crew-row")
            for kind, names in ((k, by_type[k]) for k in order[:12])
        ]
        blocks.append(ui.section("Key crew", html.Div(rows, className="crew-list"), "Behind the camera"))
    return blocks


def _gallery_tab(show: dict[str, Any]) -> list[Any]:
    images = svc.embedded(show, "images") or []
    if not images:
        return [ui.empty_state("No images yet", "TVmaze has no artwork for this show.")]
    labels = {"background": "Backgrounds", "banner": "Banners", "poster": "Posters", "typography": "Logos", "fanart": "Fan art"}
    order = ["background", "poster", "banner", "typography"]
    groups: dict[str, list[dict[str, Any]]] = {}
    for img in images:
        groups.setdefault(img.get("type") or "other", []).append(img)
    blocks = []
    for kind in sorted(groups, key=lambda k: order.index(k) if k in order else len(order)):
        tiles = []
        for img in groups[kind]:
            res = img.get("resolutions") or {}
            original = (res.get("original") or {}).get("url")
            thumb = (res.get("medium") or res.get("original") or {}).get("url")
            if thumb:
                tiles.append(html.A(html.Img(src=thumb, alt=f"{show.get('name')} {kind}", className="gallery-img"), href=original or thumb, target="_blank", rel="noreferrer", className=f"gallery-tile tile-{kind}", title="Open full size"))
        if tiles:
            blocks.append(ui.section(labels.get(kind, kind.title()), html.Div(tiles, className=f"gallery-grid grid-{kind}"), f"{len(tiles)} images"))
    return blocks


# ===================================================================== Person

def person_page(person_id: int, watchlist: list[dict[str, Any]]) -> Page:
    person = client.get_person(person_id)
    if not person:
        return "Not found", ui.empty_state("Person not found", "TVmaze has no person with that id.", [dcc.Link("Back to Discover", href="/", className="btn btn-primary")])
    watched = _watched_ids(watchlist)
    credits = client.get_person_credits(person_id)

    shows: dict[int, dict[str, Any]] = {}
    roles: dict[int, list[str]] = {}
    for credit in credits:
        show = (credit.get("_embedded") or {}).get("show") or {}
        if not show.get("id"):
            continue
        shows.setdefault(show["id"], show)
        character = (((credit.get("_links") or {}).get("character") or {}).get("name")) or "Cast"
        if character not in roles.setdefault(show["id"], []):
            roles[show["id"]].append(character + (" (voice)" if credit.get("voice") else ""))
    ordered = sorted(shows.values(), key=lambda s: (s.get("premiered") or ""), reverse=True)

    born = svc.parse_date(person.get("birthday"))
    died = svc.parse_date(person.get("deathday"))
    age = None
    if born:
        end = died or date.today()
        age = end.year - born.year - ((end.month, end.day) < (born.month, born.day))
    facts = [
        ("Born", f"{born.strftime('%d %b %Y')}" + (f" (age {age})" if age is not None and not died else "")) if born else None,
        ("Died", f"{died.strftime('%d %b %Y')} (aged {age})") if died else None,
        ("From", (person.get("country") or {}).get("name")) if person.get("country") else None,
        ("Credits", f"{len(ordered)} shows on TVmaze"),
    ]
    header = html.Section(
        [
            ui.poster(person, "original", "person-hero-photo"),
            html.Div(
                [
                    html.Div("Cast explorer", className="kicker"),
                    html.H1(person.get("name") or "Unknown", className="page-title"),
                    html.Dl([item for fact in facts if fact for item in (html.Dt(fact[0]), html.Dd(fact[1]))], className="details details-inline"),
                    html.A("View on TVmaze ↗", href=person.get("url") or "https://www.tvmaze.com", target="_blank", rel="noreferrer", className="text-link"),
                ],
                className="person-hero-copy",
            ),
        ],
        className="person-hero",
    )
    grid = html.Div(
        [
            ui.show_card(s, s["id"] in watched, subtitle=svc.year_range(s), extra=html.Div(["as ", ", ".join(roles.get(s["id"], []))], className="card-sub role-line"))
            for s in ordered
        ],
        className="card-grid",
    )
    return person.get("name") or "Person", html.Div(
        [header, ui.section("Appears in", grid if ordered else ui.empty_state("No credits", "No TV credits listed."), "Filmography"), ui.tvmaze_credit(person.get("url"))],
        className="page",
    )


# ==================================================================== Tonight

def tonight_page(country: str, mode: str, day: int, watchlist: list[dict[str, Any]]) -> Page:
    country = country if country in COUNTRY_NAMES else "GB"
    mode = "web" if mode == "web" else "tv"
    day = max(-1, min(6, day))
    target = date.today() + timedelta(days=day)
    watched = _watched_ids(watchlist)

    def href(**changes: Any) -> str:
        params = {"country": country, "mode": mode, "day": day, **changes}
        return f"/tonight?country={params['country']}&mode={params['mode']}&day={params['day']}"

    raw = client.get_web_schedule(target.isoformat()) if mode == "web" else client.get_schedule(country, target.isoformat())
    entries = svc.schedule_entries(raw)

    day_links = []
    for offset in range(-1, 7):
        d = date.today() + timedelta(days=offset)
        label = {-1: "Yesterday", 0: "Today", 1: "Tomorrow"}.get(offset, d.strftime("%a"))
        day_links.append(
            dcc.Link([html.Span(label, className="day-name"), html.Span(d.strftime("%d %b"), className="day-date")], href=href(day=offset), className="day-pill" + (" is-active" if offset == day else ""))
        )

    controls = html.Div(
        [
            html.Div(
                [
                    dcc.Link("📺 Broadcast TV", href=href(mode="tv"), className="seg" + (" is-active" if mode == "tv" else "")),
                    dcc.Link("▶ Streaming", href=href(mode="web"), className="seg" + (" is-active" if mode == "web" else "")),
                ],
                className="segmented",
            ),
            html.Div(
                [dcc.Link(code, href=href(country=code), className="country-pill" + (" is-active" if code == country else ""), title=name) for code, name in COUNTRIES],
                className="country-pills",
            ) if mode == "tv" else html.Div("Streaming releases worldwide", className="muted"),
        ],
        className="schedule-controls",
    )

    slots: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        stamp = svc.parse_airstamp(entry["episode"].get("airstamp"))
        key = stamp.astimezone().strftime("%H:%M") if stamp and (mode == "tv" or entry["episode"].get("airtime")) else "All day"
        slots.setdefault(key, []).append(entry)

    rows = []
    for slot, items in sorted(slots.items(), key=lambda kv: ("" if kv[0] == "All day" else kv[0])):
        items.sort(key=lambda e: -(e["show"].get("weight") or 0))
        rows.append(
            html.Div(
                [
                    html.Div(slot, className="slot-time"),
                    html.Div([_schedule_row(e, watched) for e in items], className="slot-items"),
                ],
                className="slot",
            )
        )

    title = f"{'Streaming' if mode == 'web' else COUNTRY_NAMES[country] + ' TV'} · {target.strftime('%A %d %B')}"
    header = html.Div(
        [html.Div("TV guide", className="kicker"), html.H1(title, className="page-title"), html.P(f"{len(entries)} episodes · times shown in your local time zone", className="page-sub")],
        className="page-head",
    )
    body = html.Div(rows, className="timeline") if rows else ui.empty_state("Nothing scheduled", "TVmaze has no listings for this day and country. Try another country or day.")
    return "Tonight", html.Div([header, html.Div(day_links, className="day-pills"), controls, body, ui.tvmaze_credit()], className="page")


def _schedule_row(entry: dict[str, Any], watched: set[int]) -> html.Div:
    show, ep = entry["show"], entry["episode"]
    return html.Div(
        [
            dcc.Link(ui.poster(show, "medium", "thumb"), href=ui.show_href(show["id"])),
            html.Div(
                [
                    dcc.Link(show.get("name") or "Untitled", href=ui.show_href(show["id"]), className="row-title"),
                    html.Div([html.Span(svc.episode_code(ep), className="code-pill"), html.Span(ep.get("name") or "")], className="row-ep"),
                    html.Div([html.Span(svc.network_name(show)), html.Span(f"{ep.get('runtime')} min") if ep.get("runtime") else None, html.Span(" · ".join((show.get("genres") or [])[:2]))], className="meta-line small"),
                ],
                className="row-copy",
            ),
            ui.rating_badge(svc.rating_of(show)),
            ui.watch_button(show["id"], show["id"] in watched, compact=True),
        ],
        className="sched-row",
    )


# ================================================================== Watchlist

def watchlist_page(watchlist: list[dict[str, Any]]) -> Page:
    if not watchlist:
        return "Watchlist", html.Div(
            [
                ui.empty_state(
                    "Your watchlist is empty",
                    "Add shows with the + button and they'll appear here with a live countdown to the next episode. Saved in this browser.",
                    [dcc.Link("Discover shows", href="/", className="btn btn-primary"), dcc.Link("What's on tonight", href="/tonight", className="btn btn-ghost")],
                    icon="♡",
                )
            ],
            className="page",
        )

    summaries = _fetch_summaries([int(i["id"]) for i in watchlist])
    now = datetime.now(timezone.utc)
    soon, later, none = [], [], []
    for item in watchlist:
        show = summaries.get(int(item["id"])) or _stored_show(item)
        upcoming = svc.embedded(show, "nextepisode")
        when = svc.episode_datetime(upcoming) if upcoming else None
        bucket = soon if when and when - now <= timedelta(days=7) else later if upcoming else none
        bucket.append((when or datetime.max.replace(tzinfo=timezone.utc), show))

    def group(title: str, kicker: str, items: list[tuple[datetime, dict[str, Any]]]) -> Any:
        if not items:
            return None
        items.sort(key=lambda pair: pair[0])
        return ui.section(title, html.Div([_watch_row(show) for _, show in items], className="watch-list"), kicker)

    head = html.Div(
        [
            html.Div([html.Div("Saved in this browser", className="kicker"), html.H1("Your watchlist", className="page-title"), html.P(f"{len(watchlist)} shows · {len(soon)} airing this week", className="page-sub")]),
            html.Button("⤓ Add upcoming to calendar (.ics)", id={"type": "export", "kind": "wl-ics", "id": 0}, n_clicks=0, className="btn btn-primary", disabled=not (soon or later)),
        ],
        className="page-head with-action",
    )
    return "Watchlist", html.Div(
        [head, group("Airing this week", "Soon", soon), group("Coming later", "Scheduled", later), group("No upcoming episodes", "Finished or on a break", none), ui.tvmaze_credit()],
        className="page",
    )


def _watch_row(show: dict[str, Any]) -> html.Div:
    upcoming = svc.embedded(show, "nextepisode")
    previous = svc.embedded(show, "previousepisode")
    if upcoming:
        info = html.Div(
            [
                html.Div("Next episode", className="stat-label"),
                html.Div([html.Span(svc.episode_code(upcoming), className="code-pill"), upcoming.get("name") or "TBA"], className="row-ep"),
                html.Div([html.Span(svc.format_airtime(upcoming)), ui.countdown(upcoming)], className="meta-line small"),
            ],
            className="watch-next",
        )
    elif previous:
        info = html.Div(
            [
                html.Div("Final episode" if show.get("status") == "Ended" else "Last aired", className="stat-label"),
                html.Div([html.Span(svc.episode_code(previous), className="code-pill"), previous.get("name") or ""], className="row-ep"),
                html.Div(svc.format_date(previous.get("airdate")), className="meta-line small"),
            ],
            className="watch-next",
        )
    else:
        info = html.Div("No episode information", className="muted watch-next")
    return html.Div(
        [
            dcc.Link(ui.poster(show, "medium", "thumb thumb-lg"), href=ui.show_href(show["id"])),
            html.Div(
                [
                    dcc.Link(show.get("name") or "Untitled", href=ui.show_href(show["id"]), className="row-title"),
                    html.Div([ui.status_pill(show.get("status")), html.Span(svc.network_name(show)) if svc.network(show) else None, ui.rating_badge(svc.rating_of(show)) if show.get("rating") else None], className="meta-line small"),
                ],
                className="row-copy",
            ),
            info,
            ui.watch_button(show["id"], True),
        ],
        className="watch-row",
    )


# ==================================================================== Compare

def compare_page(a_id: int | None, b_id: int | None, watchlist: list[dict[str, Any]], viewed: list[dict[str, Any]]) -> Page:
    a = client.get_show(a_id) if a_id else None
    b = client.get_show(b_id) if b_id else None
    head = html.Div(
        [html.Div("Head to head", className="kicker"), html.H1("Compare shows", className="page-title"), html.P("Pick two shows to compare ratings, length and how they hold up episode by episode.", className="page-sub")],
        className="page-head",
    )

    if not (a and b):
        keep = a or b
        keep_id = keep.get("id") if keep else None
        suggestions = []
        seen = set()
        for item in (watchlist or []) + (viewed or []):
            sid = int(item["id"])
            if sid == keep_id or sid in seen:
                continue
            seen.add(sid)
            target = f"/compare?a={keep_id}&b={sid}" if keep_id else f"/compare?a={sid}"
            suggestions.append(dcc.Link([ui.poster(_stored_show(item), "medium", "thumb"), html.Span(item.get("name"))], href=target, className="pick-card"))
        picker = html.Div(
            [
                html.Div(
                    [ui.poster(keep, "medium", "thumb thumb-lg"), html.Div([html.Div("Show A", className="stat-label"), html.Div(keep.get("name"), className="row-title")])],
                    className="picked",
                ) if keep else None,
                html.H2(f"Choose a show to compare with {keep.get('name')}" if keep else "Choose the first show", className="section-title"),
                html.Div(
                    [
                        html.Span("⌕", className="search-glyph"),
                        dcc.Input(id="compare-search", type="search", placeholder="Search for a show and press Enter…", debounce=True, className="search-input", autoComplete="off", autoFocus=True),
                        dcc.Store(id="compare-keep", data=keep_id),
                    ],
                    className="search-box search-xl",
                ),
                html.Div(id="compare-results", className="pick-grid"),
                html.Div([html.Div("From your watchlist and history", className="stat-label"), html.Div(suggestions, className="pick-grid")], className="suggest") if suggestions else None,
            ],
            className="compare-picker",
        )
        return "Compare", html.Div([head, picker], className="page")

    stats = [svc.show_stats(a), svc.show_stats(b)]
    shows = [a, b]

    def winner(values: list[float | None]) -> list[str]:
        if None in values or values[0] == values[1]:
            return ["", ""]
        return ["is-win", ""] if values[0] > values[1] else ["", "is-win"]

    rows_spec: list[tuple[str, list[Any], list[str]]] = []
    ratings = [svc.rating_of(s) for s in shows]
    rows_spec.append(("TVmaze rating", [ui.rating_badge(r) for r in ratings], winner(ratings)))
    avg_eps = [st["avg_episode_rating"] for st in stats]
    rows_spec.append(("Avg episode rating", [f"★ {v:.2f}" if v else "—" for v in avg_eps], winner(avg_eps)))
    rows_spec.append(("Status", [ui.status_pill(s.get("status")) for s in shows], ["", ""]))
    rows_spec.append(("On air", [svc.year_range(s) for s in shows], ["", ""]))
    rows_spec.append(("Seasons", [str(st["seasons"]) for st in stats], ["", ""]))
    rows_spec.append(("Episodes", [f"{st['episodes']:,}" for st in stats], ["", ""]))
    rows_spec.append(("Binge time", [svc.format_duration(st["minutes"]) for st in stats], ["", ""]))
    rows_spec.append(("Episode length", [f"{s.get('averageRuntime') or s.get('runtime') or '—'} min" for s in shows], ["", ""]))
    rows_spec.append(("Network", [svc.network_name(s) for s in shows], ["", ""]))
    shared = set(a.get("genres") or []) & set(b.get("genres") or [])
    rows_spec.append((
        "Genres",
        [html.Div([ui.chip(g, class_name="chip chip-sm" + (" chip-shared" if g in shared else "")) for g in s.get("genres") or []] or "—", className="chip-row tight") for s in shows],
        ["", ""],
    ))
    rows_spec.append((
        "Best episode",
        [html.Span([html.Span(svc.episode_code(st["best"]), className="code-pill"), st["best"].get("name"), " ", ui.rating_badge(svc.rating_of(st["best"]))]) if st["best"] else "—" for st in stats],
        ["", ""],
    ))

    header_cells = [html.Div(className="cmp-label")]
    for idx, s in enumerate(shows):
        other = shows[1 - idx]
        header_cells.append(
            html.Div(
                [
                    dcc.Link(ui.poster(s, "medium", "cmp-poster"), href=ui.show_href(s["id"])),
                    dcc.Link(s.get("name"), href=ui.show_href(s["id"]), className="row-title"),
                    dcc.Link("Change", href=f"/compare?a={other['id']}", className="text-link small"),
                ],
                className=f"cmp-head cmp-{'ab'[idx]}",
            )
        )
    table = html.Div(
        [html.Div(header_cells, className="cmp-row cmp-header")]
        + [
            html.Div([html.Div(label, className="cmp-label")] + [html.Div(v, className=f"cmp-cell {w}") for v, w in zip(values, wins)], className="cmp-row")
            for label, values, wins in rows_spec
        ],
        className="cmp-table",
    )
    trend = charts.compare_trend(a, b)
    return f"{a.get('name')} vs {b.get('name')}", html.Div(
        [
            head,
            html.Div([dcc.Link("⇄ Swap sides", href=f"/compare?a={b['id']}&b={a['id']}", className="btn btn-ghost")], className="toolbar"),
            table,
            ui.section("Episode ratings, side by side", html.Div(charts.graph(trend), className="chart-card"), "Trajectory") if trend else None,
            ui.tvmaze_credit(),
        ],
        className="page",
    )


def compare_results(query: str, keep_id: int | None) -> list[Any]:
    results = client.search_shows(query)
    cards = []
    for result in results:
        show = result.get("show") or {}
        sid = show.get("id")
        if not sid or sid == keep_id:
            continue
        target = f"/compare?a={keep_id}&b={sid}" if keep_id else f"/compare?a={sid}"
        cards.append(dcc.Link([ui.poster(show, "medium", "thumb"), html.Span([show.get("name"), html.Span(f" {svc.year_range(show)}", className="muted")])], href=target, className="pick-card"))
    return cards or [html.P("No shows match that search.", className="muted")]


def not_found_page() -> Page:
    return "Not found", ui.empty_state(
        "Page not found", "That page doesn't exist. Head back to Discover to find something to watch.",
        [dcc.Link("Go to Discover", href="/", className="btn btn-primary")], icon="?",
    )
