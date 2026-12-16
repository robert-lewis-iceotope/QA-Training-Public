"""Reusable UI building blocks shared by the pages in views/."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from dash import dcc, html

import services as svc

# ----------------------------------------------------------------------- links


def show_href(show_id: Any, tab: str | None = None) -> str:
    return f"/show/{show_id}" + (f"?tab={tab}" if tab and tab != "overview" else "")


def search_href(query: str) -> str:
    return f"/search?q={quote(query)}"


def compare_href(a_id: Any, b_id: Any = None) -> str:
    """The compare page with show A (and B) chosen. ``a_id`` may be None."""
    if a_id and b_id:
        return f"/compare?a={a_id}&b={b_id}"
    return f"/compare?a={a_id or b_id}"


def external_link(children: Any, href: str | None, class_name: str | None = None, **props: Any) -> html.A:
    """A link that opens in a new tab without sending a referrer."""
    if class_name:
        props["className"] = class_name
    return html.A(children, href=href, target="_blank", rel="noreferrer", **props)


# --------------------------------------------------------------------- pieces


def poster(item: dict[str, Any], size: str = "medium", class_name: str = "poster") -> html.Img | html.Div:
    """A poster image, or an initials tile when TVmaze has no image."""
    name = item.get("name") or "Untitled"
    url = svc.show_image(item, size)
    if url:
        return html.Img(src=url, alt=f"{name} poster", className=class_name)
    return html.Div(
        [html.Span(svc.initials(name), className="fallback-initials"), html.Span(name, className="fallback-name")],
        className=f"{class_name} poster-fallback",
        role="img",
        **{"aria-label": f"{name} (no poster)"},
    )


def rating_badge(value: float | None, class_name: str = "") -> html.Span:
    tier = svc.rating_tier(value)
    label = f"{value:.1f}" if value is not None else "N/R"
    return html.Span(
        [html.Span("★", className="star", **{"aria-hidden": "true"}), label],
        className=f"rating-badge tier-{tier} {class_name}".strip(),
        title=f"Rated {label} out of 10" if value is not None else "Not rated yet",
    )


def status_pill(status: str | None) -> html.Span:
    status = status or "Unknown"
    klass = {"Running": "running", "Ended": "ended", "In Development": "dev"}.get(status, "tbd")
    return html.Span([html.Span(className="dot"), status], className=f"status-pill status-{klass}")


def chip(text: str, href: str | None = None, class_name: str = "chip") -> Any:
    return dcc.Link(text, href=href, className=f"{class_name} is-link") if href else html.Span(text, className=class_name)


def watch_label(watched: bool, compact: bool) -> list[Any]:
    if compact:
        return [html.Span("✓" if watched else "+", **{"aria-hidden": "true"})]
    return [html.Span("✓" if watched else "+", className="watch-icon"), "In watchlist" if watched else "Add to watchlist"]


def watch_class(watched: bool, compact: bool) -> str:
    return " ".join(c for c in ("watch-btn", "is-watched" if watched else "", "compact" if compact else "") if c)


def watch_button(show_id: Any, watched: bool, compact: bool = False) -> html.Button:
    return html.Button(
        watch_label(watched, compact),
        id={"type": "watch-toggle", "id": int(show_id), "variant": "compact" if compact else "full"},
        n_clicks=0,
        className=watch_class(watched, compact),
        title="Remove from watchlist" if watched else "Add to watchlist",
        type="button",
    )


def show_card(
    show: dict[str, Any],
    watched: bool | None = None,
    subtitle: str | None = None,
    extra: Any = None,
) -> html.Div:
    """Poster card used in rails and grids."""
    sid = show.get("id")
    sub = subtitle if subtitle is not None else " · ".join(
        p for p in ((show.get("premiered") or "")[:4], svc.network_name(show) if svc.network(show) else "") if p
    )
    return html.Div(
        [
            dcc.Link(
                [
                    html.Div(
                        [poster(show), rating_badge(svc.rating_of(show), "on-poster")],
                        className="card-media",
                    ),
                    html.Div(
                        [html.Div(show.get("name") or "Untitled", className="card-title"), html.Div(sub, className="card-sub"), extra],
                        className="card-body",
                    ),
                ],
                href=show_href(sid),
                className="card-link",
            ),
            watch_button(sid, watched, compact=True) if watched is not None and sid else None,
        ],
        className="show-card",
    )


def section(title: str, children: Any, kicker: str | None = None, action: Any = None, class_name: str = "") -> html.Section:
    """A titled block: optional kicker above the title, optional action on the right."""
    head = html.Div(
        [html.Div([html.Div(kicker, className="kicker") if kicker else None, html.H2(title, className="section-title")]), action],
        className="section-head",
    )
    return html.Section([head, children], className=f"block {class_name}".strip())


def rail(title: str, children: list[Any], kicker: str | None = None, action: Any = None, class_name: str = "") -> html.Section:
    """A titled, horizontally scrolling row of cards."""
    return section(title, html.Div(children, className="rail", tabIndex="0"), kicker, action, class_name)


def page_head(kicker: str, title: Any, sub: str, action: Any = None) -> html.Div:
    """The kicker, title and subtitle at the top of a page, with an optional action button."""
    copy = [html.Div(kicker, className="kicker"), html.H1(title, className="page-title"), html.P(sub, className="page-sub")]
    if action is None:
        return html.Div(copy, className="page-head")
    return html.Div([html.Div(copy), action], className="page-head with-action")


def backdrop(url: str | None) -> list[html.Div]:
    """The blurred background image and shade behind a hero section."""
    return [
        html.Div(className="hero-bg", style={"backgroundImage": f"url('{url}')"} if url else {}),
        html.Div(className="hero-shade"),
    ]


def stat_tile(label: str, value: str, hint: str | None = None) -> html.Div:
    return html.Div(
        [html.Div(label, className="stat-label"), html.Div(value, className="stat-value"), html.Div(hint, className="stat-hint") if hint else None],
        className="stat-tile",
    )


def countdown(episode: dict[str, Any]) -> html.Span:
    """Relative time that assets/app.js keeps ticking every second."""
    when = svc.episode_datetime(episode)
    return html.Span(
        svc.humanize_delta(when),
        className="countdown",
        **({"data-airstamp": when.isoformat()} if when else {}),
    )


def empty_state(title: str, message: str, actions: list[Any] | None = None, icon: str = "◎") -> html.Div:
    return html.Div(
        [
            html.Div(icon, className="empty-icon", **{"aria-hidden": "true"}),
            html.H2(title, className="empty-title"),
            html.P(message, className="empty-copy"),
            html.Div(actions or [], className="empty-actions"),
        ],
        className="empty-state",
    )


def not_found_state(title: str, message: str) -> html.Div:
    return empty_state(title, message, [dcc.Link("Back to Discover", href="/", className="btn btn-primary")])


def error_state(message: str, retry_href: str = "/") -> html.Div:
    return empty_state(
        "Something went wrong",
        message,
        [dcc.Link("Try again", href=retry_href, className="btn btn-primary", refresh=True), dcc.Link("Go to Discover", href="/", className="btn btn-ghost")],
        icon="!",
    )


def search_box(box_id: str, placeholder: str, class_name: str = "", autofocus: bool = False) -> html.Div:
    return html.Label(
        [
            html.Span("⌕", className="search-glyph", **{"aria-hidden": "true"}),
            dcc.Input(
                id={"type": "search-box", "id": box_id},
                type="search",
                placeholder=placeholder,
                debounce=False,
                autoComplete="off",
                autoFocus=autofocus,
                className="search-input",
            ),
            html.Kbd("/", className="search-kbd", title="Press / to search") if box_id == "nav" else None,
            html.Button("Search", id={"type": "search-go", "id": box_id}, n_clicks=0, className="search-go", type="button"),
        ],
        className=f"search-box {class_name}".strip(),
        title="Search TV shows",
    )


def tvmaze_credit(url: str | None = None) -> html.P:
    return html.P(
        ["Show data from ", external_link("TVmaze", url or "https://www.tvmaze.com/"), " · CC BY-SA 4.0"],
        className="credit",
    )
