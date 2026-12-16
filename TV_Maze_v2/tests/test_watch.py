"""Unit tests for watch.py (TMDB where-to-watch) with a mocked session (no network)."""

import sys
import unittest
from pathlib import Path
from unittest import mock

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from watch import DISABLED, OK, UNAVAILABLE, UNMATCHED, TMDBClient  # noqa: E402

SHOW = {"id": 1, "externals": {"imdb": "tt0903747", "thetvdb": 81189}}
FOUND = {"tv_results": [{"id": 1396}]}
GB = {"link": "https://www.themoviedb.org/tv/1396/watch?locale=GB", "flatrate": [{"provider_id": 8, "provider_name": "Netflix"}]}
PROVIDERS = {"results": {"GB": GB}}


def response(status=200, payload=None, bad_json=False):
    resp = mock.Mock(status_code=status)
    if bad_json:
        resp.json.side_effect = ValueError("bad json")
    else:
        resp.json.return_value = payload
    return resp


def make_client(*responses, key="abc123", **kwargs):
    session = mock.Mock(spec=requests.Session)
    session.headers = {}
    session.get.side_effect = list(responses)
    return TMDBClient(key, session, **kwargs), session


def urls(session):
    return [c[0][0] for c in session.get.call_args_list]


class TMDBClientTests(unittest.TestCase):
    def test_disabled_without_key_makes_no_requests(self):
        client, session = make_client(key="")
        self.assertFalse(client.enabled)
        self.assertEqual(client.lookup(SHOW, "GB"), (DISABLED, {}))
        session.get.assert_not_called()

    def test_v3_key_goes_in_query_string(self):
        client, session = make_client(response(payload=FOUND), response(payload=PROVIDERS))
        client.lookup(SHOW, "GB")
        self.assertEqual(session.get.call_args_list[0][1]["params"], {"external_source": "imdb_id", "api_key": "abc123"})
        self.assertNotIn("Authorization", session.headers)

    def test_v4_token_goes_in_bearer_header(self):
        client, session = make_client(response(payload=FOUND), response(payload=PROVIDERS), key="eyJhbGciOi.test")
        client.lookup(SHOW, "GB")
        self.assertEqual(session.headers["Authorization"], "Bearer eyJhbGciOi.test")
        self.assertNotIn("api_key", session.get.call_args_list[0][1]["params"])

    def test_returns_region_block(self):
        client, session = make_client(response(payload=FOUND), response(payload=PROVIDERS))
        self.assertEqual(client.lookup(SHOW, "gb"), (OK, GB))
        self.assertTrue(urls(session)[1].endswith("/tv/1396/watch/providers"))

    def test_region_with_no_providers_is_ok_and_empty(self):
        client, _ = make_client(response(payload=FOUND), response(payload={"results": {"US": {}}}))
        self.assertEqual(client.lookup(SHOW, "GB"), (OK, {}))

    def test_falls_back_to_tvdb_id(self):
        client, session = make_client(response(payload={"tv_results": []}), response(payload=FOUND), response(payload=PROVIDERS))
        self.assertEqual(client.lookup(SHOW, "GB")[0], OK)
        self.assertIn("/find/81189", urls(session)[1])
        self.assertEqual(session.get.call_args_list[1][1]["params"]["external_source"], "tvdb_id")

    def test_404_on_imdb_still_tries_tvdb(self):
        client, session = make_client(response(404), response(payload=FOUND), response(payload=PROVIDERS))
        self.assertEqual(client.lookup(SHOW, "GB")[0], OK)
        self.assertEqual(session.get.call_count, 3)

    def test_unmatched_show(self):
        client, session = make_client(response(payload={"tv_results": []}))
        self.assertEqual(client.lookup({"externals": {"imdb": "tt1"}}, "GB"), (UNMATCHED, {}))
        self.assertEqual(session.get.call_count, 1)

    def test_show_without_ids_is_unmatched_without_requests(self):
        client, session = make_client()
        self.assertEqual(client.lookup({"externals": {}}, "GB"), (UNMATCHED, {}))
        self.assertEqual(client.lookup({}, "GB"), (UNMATCHED, {}))
        session.get.assert_not_called()

    def test_http_errors_are_unavailable_and_not_cached(self):
        client, session = make_client(response(401), response(payload=FOUND), response(payload=PROVIDERS), cooldown=0)
        self.assertEqual(client.lookup(SHOW, "GB"), (UNAVAILABLE, {}))
        self.assertEqual(client.lookup(SHOW, "GB")[0], OK)
        self.assertEqual(session.get.call_count, 3)

    def test_failure_starts_cooldown(self):
        client, session = make_client(requests.ConnectTimeout(), cooldown=300)
        self.assertEqual(client.lookup(SHOW, "GB")[0], UNAVAILABLE)
        self.assertEqual(client.lookup({"id": 2, "externals": {"imdb": "tt2"}}, "GB")[0], UNAVAILABLE)
        self.assertEqual(session.get.call_count, 1)

    def test_network_errors_are_unavailable(self):
        for exc in (requests.ConnectionError(), requests.Timeout()):
            client, _ = make_client(exc)
            self.assertEqual(client.lookup(SHOW, "GB"), (UNAVAILABLE, {}))

    def test_malformed_json_never_raises(self):
        bodies = [
            response(bad_json=True),
            response(payload=["not", "a", "dict"]),
            response(payload="blocked"),
        ]
        for body in bodies:
            client, _ = make_client(body)
            self.assertEqual(client.lookup(SHOW, "GB"), (UNAVAILABLE, {}))

    def test_odd_find_results_are_skipped(self):
        odd = {"tv_results": [None, {"id": "abc"}, {"name": "no id"}]}
        client, _ = make_client(response(payload=odd), response(payload={"tv_results": "x"}))
        self.assertEqual(client.lookup(SHOW, "GB"), (UNMATCHED, {}))

    def test_odd_region_block_is_empty(self):
        client, _ = make_client(response(payload=FOUND), response(payload={"results": {"GB": "x"}}))
        self.assertEqual(client.lookup(SHOW, "GB"), (OK, {}))

    def test_unexpected_exception_is_contained(self):
        client, session = make_client()
        session.get.side_effect = RuntimeError("boom")
        with self.assertLogs("watch", "ERROR"):
            self.assertEqual(client.lookup(SHOW, "GB"), (UNAVAILABLE, {}))

    def test_responses_are_cached(self):
        client, session = make_client(response(payload=FOUND), response(payload=PROVIDERS))
        client.lookup(SHOW, "GB")
        client.lookup(SHOW, "GB")
        self.assertEqual(session.get.call_count, 2)

    def test_cache_is_bounded(self):
        client, _ = make_client(*[response(payload={"tv_results": []}) for _ in range(5)], max_entries=3)
        for i in range(5):
            client.lookup({"externals": {"imdb": f"tt{i}"}}, "GB")
        self.assertEqual(len(client._cache), 3)

    def test_api_key_not_logged_or_cached(self):
        client, _ = make_client(response(500), key="secret-key")
        with self.assertLogs("watch", "WARNING") as logs:
            client.lookup(SHOW, "GB")
        self.assertNotIn("secret-key", "\n".join(logs.output))
        self.assertNotIn("secret-key", repr(client._cache))


if __name__ == "__main__":
    unittest.main()