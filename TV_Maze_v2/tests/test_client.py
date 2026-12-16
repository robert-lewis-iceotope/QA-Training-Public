"""Unit tests for client.py with a mocked requests session (no network)."""

import sys
import unittest
from pathlib import Path
from unittest import mock

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from client import TVMazeClient, TVMazeError  # noqa: E402


def response(status=200, payload=None, bad_json=False):
    resp = mock.Mock(status_code=status)
    if bad_json:
        resp.json.side_effect = ValueError("bad json")
    else:
        resp.json.return_value = payload
    return resp


def make_client(*responses):
    session = mock.Mock(spec=requests.Session)
    session.headers = {}
    session.get.side_effect = list(responses)
    return TVMazeClient(session, backoff=0), session


class ClientTests(unittest.TestCase):
    def test_sets_user_agent(self):
        client, session = make_client()
        self.assertIn("ShowScout", session.headers["User-Agent"])

    def test_search_returns_list(self):
        client, _ = make_client(response(payload=[{"score": 1, "show": {"id": 1}}]))
        self.assertEqual(client.search_shows("x")[0]["show"]["id"], 1)

    def test_404_returns_none(self):
        client, _ = make_client(response(404))
        self.assertIsNone(client.get_show(999999))

    def test_responses_are_cached(self):
        client, session = make_client(response(payload={"id": 1}))
        client.get_show(1)
        client.get_show(1)
        self.assertEqual(session.get.call_count, 1)

    def test_retries_on_429_then_succeeds(self):
        client, session = make_client(response(429), response(payload=[]))
        self.assertEqual(client.search_shows("x"), [])
        self.assertEqual(session.get.call_count, 2)

    def test_gives_up_after_repeated_5xx(self):
        client, session = make_client(response(503), response(503), response(503))
        with self.assertRaisesRegex(TVMazeError, "temporarily unavailable"):
            client.search_shows("x")
        self.assertEqual(session.get.call_count, 3)

    def test_timeout_is_friendly(self):
        client, _ = make_client(requests.Timeout())
        with self.assertRaisesRegex(TVMazeError, "too long"):
            client.search_shows("x")

    def test_connection_error_is_friendly(self):
        client, _ = make_client(requests.ConnectionError())
        with self.assertRaisesRegex(TVMazeError, "internet connection"):
            client.search_shows("x")

    def test_bad_json_is_friendly(self):
        client, _ = make_client(response(bad_json=True))
        with self.assertRaisesRegex(TVMazeError, "unexpected"):
            client.search_shows("x")

    def test_embed_params_are_passed_as_list(self):
        client, session = make_client(response(payload={"id": 1}))
        client.get_show(1, ("episodes", "cast"))
        _, kwargs = session.get.call_args
        self.assertEqual(kwargs["params"], {"embed[]": ["episodes", "cast"]})

    def test_rate_limiter_counts_calls(self):
        client, _ = make_client(*[response(payload=[]) for _ in range(3)])
        client.max_calls = 100
        for q in ("a", "b", "c"):
            client.search_shows(q)
        self.assertEqual(len(client._calls), 3)


if __name__ == "__main__":
    unittest.main()
