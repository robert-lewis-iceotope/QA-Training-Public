"""Dash callback registration for search, profile, and cast interactions."""

from __future__ import annotations

import json
from typing import Any

from dash import ALL, Dash, Input, Output, State, callback_context, html, no_update

from .client import TVMazeClient, TVMazeError
from .components import render_cast_explorer, search_result_card
from .profile_view import render_profile


QUICK_SEARCH_IDS = {
    "quick-office": 526,
    "quick-breaking": 169,
    "quick-got": 82,
}


def _triggered_click(
    expected_type: str,
    triggered_id: Any,
    inputs_list: list[Any],
    triggered: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Return a dynamic button ID only when that exact button was clicked."""
    if not isinstance(triggered_id, dict):
        return None
    if triggered_id.get("type") != expected_type:
        return None

    event_matches = False
    for event in triggered:
        component_id, separator, prop = event.get("prop_id", "").rpartition(".")
        if not separator or prop != "n_clicks":
            continue
        try:
            event_id = json.loads(component_id)
        except json.JSONDecodeError:
            continue
        if event_id == triggered_id:
            event_matches = True
            break
    if not event_matches:
        return None

    for component in inputs_list:
        components = component if isinstance(component, list) else [component]
        for item in components:
            if not isinstance(item, dict) or item.get("property") != "n_clicks":
                continue
            pattern_id = item.get("id")
            if isinstance(pattern_id, str):
                try:
                    pattern_id = json.loads(pattern_id)
                except json.JSONDecodeError:
                    continue
            if not isinstance(pattern_id, dict):
                continue
            if pattern_id.get("type") != expected_type or pattern_id.get("id") != ["ALL"]:
                continue
            values = item.get("value")
            values = values if isinstance(values, list) else [values]
            if any(isinstance(value, int) and value > 0 for value in values):
                return triggered_id
    return None


def _unique_credits(
    credits: list[dict[str, Any]],
    current_show_id: int | None,
) -> list[dict[str, Any]]:
    """Remove duplicate and current-show credits while preserving API order."""
    unique: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    for credit in credits:
        show = (credit.get("_embedded") or {}).get("show") or {}
        show_id = show.get("id")
        if not isinstance(show_id, int):
            continue
        if show_id == current_show_id or show_id in seen_ids:
            continue
        seen_ids.add(show_id)
        unique.append(credit)
    return unique


def register_callbacks(app: Dash, client: TVMazeClient) -> None:
    """Register every interactive callback on the Dash application."""

    @app.callback(
        Output("profile-data", "data", allow_duplicate=True),
        Output("search-results", "children"),
        Output("cast-explorer-data", "data"),
        Input("search-button", "n_clicks"),
        Input("search-input", "n_submit"),
        State("search-input", "value"),
        prevent_initial_call=True,
    )
    def search_shows(
        _button_clicks: int,
        _submit_count: int,
        query: str | None,
    ) -> tuple[dict[str, Any] | None, Any, None]:
        if not query or not query.strip():
            return (
                None,
                html.Div("Enter a show name to begin.", className="notice"),
                None,
            )

        try:
            results = client.search_shows(query.strip())
        except TVMazeError as exc:
            return None, html.Div(str(exc), className="error-notice"), None

        if not results:
            return (
                None,
                html.Div(
                    [
                        html.Div("No shows found", className="notice-title"),
                        html.Div(
                            "Check the spelling or try another title.",
                            className="notice-copy",
                        ),
                    ],
                    className="notice",
                ),
                None,
            )

        if len(results) == 1:
            show_id = (results[0].get("show") or {}).get("id")
            if show_id is not None:
                try:
                    return client.get_profile(show_id), None, None
                except TVMazeError as exc:
                    return None, html.Div(str(exc), className="error-notice"), None

        cards = [search_result_card(result) for result in results]
        result_panel = html.Div(
            [
                html.Div(f"{len(results)} matches", className="matches-heading"),
                html.Div(cards, className="results-grid"),
            ],
            className="results-panel",
        )
        return None, result_panel, None

    @app.callback(
        Output("profile-data", "data", allow_duplicate=True),
        Output("cast-explorer-data", "data", allow_duplicate=True),
        Input({"type": "show-result", "id": ALL}, "n_clicks"),
        Input({"type": "show-credit-result", "id": ALL}, "n_clicks"),
        prevent_initial_call=True,
    )
    def open_selected_show(
        _search_clicks: list[int],
        _credit_clicks: list[int],
    ) -> tuple[dict[str, Any] | Any, Any]:
        if not callback_context.triggered:
            return no_update, no_update

        triggered_id = callback_context.triggered_id
        selected = _triggered_click(
            "show-result",
            triggered_id,
            callback_context.inputs_list,
            callback_context.triggered,
        ) or _triggered_click(
            "show-credit-result",
            triggered_id,
            callback_context.inputs_list,
            callback_context.triggered,
        )
        if selected is None:
            return no_update, no_update

        try:
            show = client.get_profile(selected["id"])
            return show, None
        except TVMazeError as exc:
            return {"_error": str(exc)}, None

    @app.callback(
        Output("cast-explorer-data", "data", allow_duplicate=True),
        Input({"type": "cast-member", "id": ALL}, "n_clicks"),
        State("profile-data", "data"),
        prevent_initial_call=True,
    )
    def explore_cast_member(
        _clicks: list[int],
        current_show: dict[str, Any] | None,
    ) -> dict[str, Any] | Any:
        if not callback_context.triggered:
            return no_update

        selected = _triggered_click(
            "cast-member",
            callback_context.triggered_id,
            callback_context.inputs_list,
            callback_context.triggered,
        )
        if selected is None:
            return no_update

        person_id = selected.get("id")
        if not isinstance(person_id, int):
            return no_update

        current_show = current_show or {}
        current_cast = (current_show.get("_embedded") or {}).get("cast") or []
        person_name = next(
            (
                item.get("person", {}).get("name")
                for item in current_cast
                if (item.get("person") or {}).get("id") == person_id
            ),
            "Cast member",
        )
        try:
            credits = client.get_person_cast_credits(person_id)
        except TVMazeError as exc:
            return {"person_name": person_name, "error": str(exc)}

        return {
            "person_name": person_name,
            "credits": _unique_credits(credits, current_show.get("id")),
        }

    @app.callback(
        Output("cast-explorer", "children"),
        Input("cast-explorer-data", "data"),
    )
    def update_cast_explorer(data: dict[str, Any] | None) -> Any:
        return render_cast_explorer(data)

    @app.callback(
        Output("show-content", "children"),
        Input("profile-data", "data"),
    )
    def update_show_profile(profile: dict[str, Any] | None) -> Any:
        return render_profile(profile, client)

    @app.callback(
        Output("profile-data", "data", allow_duplicate=True),
        Output("cast-explorer-data", "data", allow_duplicate=True),
        Input("quick-office", "n_clicks"),
        Input("quick-breaking", "n_clicks"),
        Input("quick-got", "n_clicks"),
        prevent_initial_call=True,
    )
    def open_quick_search(
        _office: int,
        _breaking: int,
        _game_of_thrones: int,
    ) -> tuple[dict[str, Any] | None, None]:
        show_id = QUICK_SEARCH_IDS.get(callback_context.triggered_id)
        if show_id is None:
            return no_update, no_update
        try:
            return client.get_profile(show_id), None
        except TVMazeError as exc:
            return {"_error": str(exc)}, None
