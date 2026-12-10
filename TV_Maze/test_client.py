"""Tests for the ShowScout TVmaze client."""

import responses

from .client import API_ROOT, TVMazeClient


@responses.activate
def test_search_shows_returns_matches():
    responses.add(
        responses.GET,
        f"{API_ROOT}/search/shows",
        json=[{"score": 0.9, "show": {"id": 169, "name": "Breaking Bad"}}],
        status=200,
    )

    results = TVMazeClient().search_shows("breking bad")

    assert results[0]["show"]["name"] == "Breaking Bad"


@responses.activate
def test_get_profile_returns_none_for_missing_show():
    responses.add(
        responses.GET,
        f"{API_ROOT}/shows/999999",
        json={},
        status=404,
    )

    assert TVMazeClient().get_profile(999999) is None
