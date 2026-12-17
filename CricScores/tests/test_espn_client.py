"""Tests for cricscores.espn_client: URLs, parameters and error translation."""

from __future__ import annotations

import unittest
from datetime import date

import requests

from cricscores.errors import ApiError, LeagueNotFoundError
from cricscores.espn_client import HEADER_URL, EspnClient
from tests.helpers import fake_session, load_fixture


class ScoreboardRequestTests(unittest.TestCase):
    def test_requests_the_league_url_with_timeout(self):
        session = fake_session(load_fixture("scoreboard_24198_test_match.json"))
        data = EspnClient(timeout=5, session=session).get_scoreboard("24198")

        self.assertEqual(data["leagues"][0]["id"], "24198")
        session.get.assert_called_once_with(
            "https://site.api.espn.com/apis/site/v2/sports/cricket/24198/scoreboard",
            params=None,
            timeout=5,
        )

    def test_day_is_sent_as_yyyymmdd(self):
        session = fake_session({"events": []})
        EspnClient(session=session).get_scoreboard("24198", day=date(2026, 12, 26))
        self.assertEqual(session.get.call_args.kwargs["params"], {"dates": "20261226"})

    def test_sets_a_user_agent(self):
        session = fake_session({})
        EspnClient(session=session)
        self.assertIn("CricScores", session.headers["User-Agent"])

    def test_rejects_a_non_numeric_league_id(self):
        with self.assertRaises(ValueError):
            EspnClient(session=fake_session({})).get_scoreboard("8048/../x")


class ScoreboardErrorTests(unittest.TestCase):
    def test_404_becomes_league_not_found_with_advice(self):
        session = fake_session(load_fixture("scoreboard_404.json"), status=404)
        with self.assertRaises(LeagueNotFoundError) as caught:
            EspnClient(session=session).get_scoreboard("99999999")
        self.assertIn("99999999", str(caught.exception))
        self.assertIn("--list-competitions", str(caught.exception))

    def test_other_http_errors_become_api_error(self):
        with self.assertRaises(ApiError) as caught:
            EspnClient(session=fake_session({}, status=503)).get_scoreboard("24198")
        self.assertNotIsInstance(caught.exception, LeagueNotFoundError)
        self.assertEqual(caught.exception.status, 503)

    def test_timeout_becomes_api_error(self):
        session = fake_session(error=requests.Timeout())
        with self.assertRaisesRegex(ApiError, "did not answer"):
            EspnClient(session=session).get_scoreboard("24198")

    def test_connection_failure_becomes_api_error(self):
        session = fake_session(error=requests.ConnectionError("no route"))
        with self.assertRaisesRegex(ApiError, "Could not reach ESPN"):
            EspnClient(session=session).get_scoreboard("24198")

    def test_non_json_body_becomes_api_error(self):
        session = fake_session(ValueError("not json"))
        with self.assertRaisesRegex(ApiError, "not JSON"):
            EspnClient(session=session).get_scoreboard("24198")

    def test_json_that_is_not_an_object_becomes_api_error(self):
        with self.assertRaisesRegex(ApiError, "unexpected JSON"):
            EspnClient(session=fake_session([1, 2])).get_scoreboard("24198")


class HeaderTests(unittest.TestCase):
    def test_requests_the_cricket_header(self):
        session = fake_session(load_fixture("header_cricket.json"))
        EspnClient(session=session).get_header()
        session.get.assert_called_once_with(HEADER_URL, params={"sport": "cricket"}, timeout=10.0)


if __name__ == "__main__":
    unittest.main()
