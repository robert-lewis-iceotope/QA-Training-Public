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


@responses.activate
def test_get_person_cast_credits_requests_embedded_shows():
    responses.add(
        responses.GET,
        f"{API_ROOT}/people/144/castcredits?embed=show",
        json=[
            {
                "_embedded": {
                    "show": {"id": 169, "name": "Breaking Bad"},
                }
            }
        ],
        status=200,
    )

    credits = TVMazeClient().get_person_cast_credits(144)

    assert credits[0]["_embedded"]["show"]["name"] == "Breaking Bad"
