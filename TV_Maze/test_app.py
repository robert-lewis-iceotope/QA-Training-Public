"""Tests for ShowScout callbacks and view helpers."""

import unittest

from .callbacks import _triggered_click, _unique_credits
from .components import cast_credit_card, cast_card, render_cast_explorer


class FakeClient:
    def get_person_cast_credits(self, person_id):
        return [{"_embedded": {"show": {"id": 88, "name": "Other Show"}}}]

    def get_profile(self, show_id):
        return {"id": show_id, "name": "Selected Show"}


class ClickGuardTests(unittest.TestCase):
    def test_initially_rendered_button_is_not_a_click(self):
        triggered_id = {"type": "cast-member", "id": 42}
        inputs_list = [
            {
                "id": '{"id":["ALL"],"type":"cast-member"}',
                "property": "n_clicks",
                "value": [0],
            }
        ]
        triggered = [
            {"prop_id": '{"id":42,"type":"cast-member"}.n_clicks', "value": 0}
        ]

        self.assertIsNone(
            _triggered_click("cast-member", triggered_id, inputs_list, triggered)
        )

    def test_selected_button_is_detected_by_its_id(self):
        triggered_id = {"type": "cast-member", "id": 42}
        inputs_list = [
            {
                "id": '{"id":["ALL"],"type":"cast-member"}',
                "property": "n_clicks",
                "value": [0, 1],
            }
        ]
        triggered = [
            {"prop_id": '{"id":42,"type":"cast-member"}.n_clicks', "value": None}
        ]

        self.assertEqual(
            _triggered_click("cast-member", triggered_id, inputs_list, triggered),
            triggered_id,
        )

    def test_click_from_another_pattern_type_is_ignored(self):
        triggered_id = {"type": "show-credit-result", "id": 9}
        inputs_list = [
            {
                "id": '{"id":["ALL"],"type":"show-credit-result"}',
                "property": "n_clicks",
                "value": [1],
            }
        ]
        triggered = [
            {"prop_id": '{"id":9,"type":"show-credit-result"}.n_clicks', "value": 1}
        ]

        self.assertIsNone(
            _triggered_click("cast-member", triggered_id, inputs_list, triggered)
        )

    def test_another_buttons_click_does_not_match_triggered_id(self):
        triggered_id = {"type": "cast-member", "id": 42}
        inputs_list = [
            {
                "id": '{"id":["ALL"],"type":"cast-member"}',
                "property": "n_clicks",
                "value": [1],
            }
        ]
        triggered = [
            {"prop_id": '{"id":17,"type":"cast-member"}.n_clicks', "value": 1}
        ]

        self.assertIsNone(
            _triggered_click("cast-member", triggered_id, inputs_list, triggered)
        )


class CreditViewTests(unittest.TestCase):
    def test_credits_are_deduplicated_and_current_show_is_excluded(self):
        credits = [
            {"_embedded": {"show": {"id": 1, "name": "Current"}}},
            {"_embedded": {"show": {"id": 2, "name": "Other"}}},
            {"_embedded": {"show": {"id": 2, "name": "Other"}}},
        ]

        self.assertEqual(_unique_credits(credits, current_show_id=1), [credits[1]])

    def test_cast_credit_without_show_is_skipped(self):
        self.assertIsNone(cast_credit_card({"_embedded": {}}))

    def test_cast_member_and_credits_are_interactive_buttons(self):
        actor = cast_card(
            {
                "person": {"id": 42, "name": "Actor"},
                "character": {"name": "Character"},
            }
        )
        credit = cast_credit_card(
            {"_embedded": {"show": {"id": 9, "name": "Other Show"}}}
        )
        panel = render_cast_explorer(
            {"person_name": "Actor", "credits": [{"_embedded": {"show": {"id": 9, "name": "Other Show"}}}]}
        )

        self.assertEqual(actor.id, {"type": "cast-member", "id": 42})
        self.assertEqual(credit.id, {"type": "show-credit-result", "id": 9})
        self.assertEqual(panel.className, "cast-explorer")


class DynamicCallbackTests(unittest.TestCase):
    def setUp(self):
        from .app import create_app

        self.app = create_app(FakeClient())
        self.http = self.app.server.test_client()

    def test_cast_click_loads_credits(self):
        callback = next(
            key
            for key, value in self.app.callback_map.items()
            if any("cast-member" in item["id"] for item in value["inputs"])
        )
        response = self.http.post(
            "/_dash-update-component",
            json={
                "output": callback,
                "outputs": {"id": "cast-explorer-data", "property": "data"},
                "inputs": [
                    {
                        "id": '{"id":["ALL"],"type":"cast-member"}',
                        "property": "n_clicks",
                        "value": [1],
                    }
                ],
                "state": [
                    {
                        "id": "profile-data",
                        "property": "data",
                        "value": {
                            "id": 1,
                            "_embedded": {
                                "cast": [
                                    {"person": {"id": 144, "name": "Actor"}}
                                ]
                            },
                        },
                    }
                ],
                "changedPropIds": [
                    '{"id":144,"type":"cast-member"}.n_clicks'
                ],
            },
        )

        self.assertEqual(
            response.get_json()["response"]["cast-explorer-data"]["data"][
                "person_name"
            ],
            "Actor",
        )

    def test_credited_show_click_opens_profile(self):
        callback = next(
            key
            for key, value in self.app.callback_map.items()
            if len(value["inputs"]) == 2
            and "show-credit-result" in value["inputs"][1]["id"]
        )
        response = self.http.post(
            "/_dash-update-component",
            json={
                "output": callback,
                "outputs": [
                    {"id": "profile-data", "property": "data"},
                    {"id": "cast-explorer-data", "property": "data"},
                ],
                "inputs": [
                    {
                        "id": '{"id":["ALL"],"type":"show-result"}',
                        "property": "n_clicks",
                        "value": [],
                    },
                    {
                        "id": '{"id":["ALL"],"type":"show-credit-result"}',
                        "property": "n_clicks",
                        "value": [1],
                    },
                ],
                "state": [],
                "changedPropIds": [
                    '{"id":88,"type":"show-credit-result"}.n_clicks'
                ],
            },
        )

        self.assertEqual(
            response.get_json()["response"]["profile-data"]["data"]["id"],
            88,
        )


if __name__ == "__main__":
    unittest.main()
