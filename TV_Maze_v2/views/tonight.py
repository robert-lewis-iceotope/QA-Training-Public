"""TV guide (/tonight): broadcast TV by country, or worldwide streaming, grouped by local time."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from dash import dcc, html

import components as ui
import services as svc
from client import client
from config import COUNTRIES, COUNTRY_NAMES
from views.common import Page

FIRST_DAY, LAST_DAY = -1, 6  # yesterday to six days ahead
DAY_NAMES = {-1: "Yesterday", 0: "Today", 1: "Tomorrow"}
ALL_DAY = "All day"


def tonight_page(country: str, mode: str, day: int, watchlist: list[dict[str, Any]]) -> Page:
    country = country if country in COUNTRY_NAMES else "GB"
    mode = "web" if mode == "web" else "tv"
    day = max(FIRST_DAY, min(LAST_DAY, day))
    target = date.today() + timedelta(days=day)

    def href(**changes: Any) -> str:
        params = {"country": country, "mode": mode, "day": day, **changes}
        return f"/tonight?country={params['country']}&mode={params['mode']}&day={params['day']}"

    raw = client.get_web_schedule(target.isoformat()) if mode == "web" else client.get_schedule(country, target.isoformat())
    entries = svc.schedule_entries(raw)

    title = f"{'Streaming' if mode == 'web' else COUNTRY_NAMES[country] + ' TV'} · {target.strftime('%A %d %B')}"
    header = ui.page_head("TV guide", title, f"{len(entries)} episodes · times shown in your local time zone")
    rows = _timeline(entries, mode, svc.watched_ids(watchlist))
    body = html.Div(rows, className="timeline") if rows else ui.empty_state(
        "Nothing scheduled", "TVmaze has no listings for this day and country. Try another country or day."
    )
    return "Tonight", html.Div(
        [header, html.Div(_day_pills(day, href), className="day-pills"), _controls(country, mode, href), body, ui.tvmaze_credit()],
        className="page",
    )


def _day_pills(active: int, href: Any) -> list[dcc.Link]:
    pills = []
    for offset in range(FIRST_DAY, LAST_DAY + 1):
        d = date.today() + timedelta(days=offset)
        pills.append(
            dcc.Link(
                [html.Span(DAY_NAMES.get(offset, d.strftime("%a")), className="day-name"), html.Span(d.strftime("%d %b"), className="day-date")],
                href=href(day=offset),
                className="day-pill" + (" is-active" if offset == active else ""),
            )
        )
    return pills


def _controls(country: str, mode: str, href: Any) -> html.Div:
    """Broadcast / streaming switch, and the country picker for broadcast."""
    return html.Div(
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


def _timeline(entries: list[dict[str, Any]], mode: str, watched: set[int]) -> list[html.Div]:
    """Entries grouped into local-time slots ("All day" first), most popular first in each."""
    slots: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        stamp = svc.parse_airstamp(entry["episode"].get("airstamp"))
        timed = stamp and (mode == "tv" or entry["episode"].get("airtime"))
        slots.setdefault(stamp.astimezone().strftime("%H:%M") if timed else ALL_DAY, []).append(entry)

    rows = []
    for slot, items in sorted(slots.items(), key=lambda kv: "" if kv[0] == ALL_DAY else kv[0]):
        items.sort(key=lambda e: -(e["show"].get("weight") or 0))
        rows.append(
            html.Div(
                [html.Div(slot, className="slot-time"), html.Div([_schedule_row(e, watched) for e in items], className="slot-items")],
                className="slot",
            )
        )
    return rows


def _schedule_row(entry: dict[str, Any], watched: set[int]) -> html.Div:
    show, ep = entry["show"], entry["episode"]
    href = ui.show_href(show["id"])
    return html.Div(
        [
            dcc.Link(ui.poster(show, "medium", "thumb"), href=href),
            html.Div(
                [
                    dcc.Link(show.get("name") or "Untitled", href=href, className="row-title"),
                    html.Div([html.Span(svc.episode_code(ep), className="code-pill"), html.Span(ep.get("name") or "")], className="row-ep"),
                    html.Div(
                        [
                            html.Span(svc.network_name(show)),
                            html.Span(f"{ep.get('runtime')} min") if ep.get("runtime") else None,
                            html.Span(" · ".join((show.get("genres") or [])[:2])),
                        ],
                        className="meta-line small",
                    ),
                ],
                className="row-copy",
            ),
            ui.rating_badge(svc.rating_of(show)),
            ui.watch_button(show["id"], show["id"] in watched, compact=True),
        ],
        className="sched-row",
    )
