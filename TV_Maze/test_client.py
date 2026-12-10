"""Tests for the ShowScout TVmaze client."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

import requests

from . import client as client_module
from .client import API_ROOT, TVMazeClient, TVMazeError


class FakeSession:
    def __init__(self, responses: list[object]) -> None:
        self.headers: dict[str, str] = {}
        self.responses = iter(responses)
        self.calls: list[tuple[str, dict[str, str] | None, int]] = []

    def get(
        self,
        url: str,
        params: dict[str, str] | None = None,
        timeout: int = 0,
    ) -> requests.Response:
        self.calls.append((url, params, timeout))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


def make_response(
    payload: object,
    status: int = 200,
) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response.url = API_ROOT
    response._content = json.dumps(payload).encode()
    return response


class TVMazeClientTests(unittest.TestCase):
    def test_search_encodes_query_as_request_parameters(self):
        session = FakeSession(
            [make_response([{"score": 0.9, "show": {"id": 169, "name": "Breaking Bad"}}])]
        )
        client = TVMazeClient(session)

        results = client.search_shows("breking bad & more")

        self.assertEqual(results[0]["show"]["name"], "Breaking Bad")
        self.assertEqual(
            session.calls[0],
            (f"{API_ROOT}/search/shows", {"q": "breking bad & more"}, 5),
        )
        self.assertIn("ShowScout/1.0", session.headers["User-Agent"])

    def test_search_limits_results_to_ten(self):
        session = FakeSession([make_response([{"show": {"id": n}} for n in range(12)])])

        self.assertEqual(len(TVMazeClient(session).search_shows("show")), 10)

    def test_missing_profile_returns_none(self):
        session = FakeSession([make_response({}, status=404)])

        self.assertIsNone(TVMazeClient(session).get_profile(999999))

    def test_cast_credits_request_embeds_show_details(self):
        session = FakeSession(
            [
                make_response(
                    [{"_embedded": {"show": {"id": 169, "name": "Breaking Bad"}}}]
                )
            ]
        )

        credits = TVMazeClient(session).get_person_cast_credits(144)

        self.assertEqual(
            session.calls[0],
            (f"{API_ROOT}/people/144/castcredits", {"embed": "show"}, 5),
        )
        self.assertEqual(credits[0]["_embedded"]["show"]["name"], "Breaking Bad")

    def test_retries_rate_limited_request(self):
        session = FakeSession(
            [make_response({}, status=429), make_response({"id": 4})]
        )
        client = TVMazeClient(session)

        with (
            patch.object(client, "_wait_for_rate_limit"),
            patch.object(client_module.time, "sleep"),
        ):
            result = client._get("shows/4")

        self.assertEqual(result, {"id": 4})
        self.assertEqual(len(session.calls), 2)

    def test_timeout_has_user_facing_error(self):
        session = FakeSession([requests.Timeout()])

        with self.assertRaisesRegex(TVMazeError, "too long"):
            TVMazeClient(session).search_shows("show")

    def test_malformed_json_has_user_facing_error(self):
        response = requests.Response()
        response.status_code = 200
        response._content = b"not-json"

        with self.assertRaisesRegex(TVMazeError, "unexpected response"):
            TVMazeClient(FakeSession([response])).search_shows("show")

    def test_rate_limit_waits_after_twenty_requests_in_window(self):
        clock = {"now": 0.0, "delays": []}

        def monotonic() -> float:
            return clock["now"]

        def sleep(delay: float) -> None:
            clock["delays"].append(delay)
            clock["now"] += delay

        client = TVMazeClient(FakeSession([]))
        with (
            patch.object(client_module.time, "monotonic", monotonic),
            patch.object(client_module.time, "sleep", sleep),
        ):
            for _ in range(20):
                client._wait_for_rate_limit()
            client._wait_for_rate_limit()

        self.assertEqual(clock["delays"], [10.0])


if __name__ == "__main__":
    unittest.main()
