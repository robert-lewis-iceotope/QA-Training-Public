"""Cast explorer (/person/<id>): bio facts and every show the person appears in."""

from __future__ import annotations

from datetime import date
from typing import Any

from dash import html

import components as ui
import services as svc
from client import client
from services import Show
from views.common import Page


def person_page(person_id: int, watchlist: list[dict[str, Any]]) -> Page:
    person = client.get_person(person_id)
    if not person:
        return "Not found", ui.not_found_state("Person not found", "TVmaze has no person with that id.")
    watched = svc.watched_ids(watchlist)
    shows, roles = _filmography(client.get_person_credits(person_id))

    header = html.Section(
        [
            ui.poster(person, "original", "person-hero-photo"),
            html.Div(
                [
                    html.Div("Cast explorer", className="kicker"),
                    html.H1(person.get("name") or "Unknown", className="page-title"),
                    html.Dl([item for label, value in _facts(person, len(shows)) for item in (html.Dt(label), html.Dd(value))], className="details details-inline"),
                    ui.external_link("View on TVmaze ↗", person.get("url") or "https://www.tvmaze.com", "text-link"),
                ],
                className="person-hero-copy",
            ),
        ],
        className="person-hero",
    )
    grid = html.Div(
        [
            ui.show_card(s, s["id"] in watched, subtitle=svc.year_range(s), extra=html.Div(["as ", ", ".join(roles.get(s["id"], []))], className="card-sub role-line"))
            for s in shows
        ],
        className="card-grid",
    )
    return person.get("name") or "Person", html.Div(
        [
            header,
            ui.section("Appears in", grid if shows else ui.empty_state("No credits", "No TV credits listed."), "Filmography"),
            ui.tvmaze_credit(person.get("url")),
        ],
        className="page",
    )


def _filmography(credits: list[dict[str, Any]]) -> tuple[list[Show], dict[int, list[str]]]:
    """Unique shows, newest first, and the characters played in each."""
    shows: dict[int, Show] = {}
    roles: dict[int, list[str]] = {}
    for credit in credits:
        show = (credit.get("_embedded") or {}).get("show") or {}
        if not show.get("id"):
            continue
        shows.setdefault(show["id"], show)
        character = ((credit.get("_links") or {}).get("character") or {}).get("name") or "Cast"
        if character not in roles.setdefault(show["id"], []):
            roles[show["id"]].append(character + (" (voice)" if credit.get("voice") else ""))
    ordered = sorted(shows.values(), key=lambda s: s.get("premiered") or "", reverse=True)
    return ordered, roles


def _facts(person: dict[str, Any], show_count: int) -> list[tuple[str, str]]:
    born = svc.parse_date(person.get("birthday"))
    died = svc.parse_date(person.get("deathday"))
    country = (person.get("country") or {}).get("name")
    age = svc.age_on(born, died or date.today()) if born else None
    facts = []
    if born:
        facts.append(("Born", born.strftime("%d %b %Y") + ("" if died else f" (age {age})")))
    if died:
        facts.append(("Died", died.strftime("%d %b %Y") + (f" (aged {age})" if age is not None else "")))
    if country:
        facts.append(("From", country))
    facts.append(("Credits", f"{show_count} shows on TVmaze"))
    return facts
