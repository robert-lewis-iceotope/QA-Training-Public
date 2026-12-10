"""Tests for ShowScout Dash callback helpers."""

import unittest

from .app import _has_clicks


class ClickGuardTests(unittest.TestCase):
    def test_initially_rendered_buttons_do_not_count_as_clicks(self):
        self.assertFalse(_has_clicks([0, 0, None]))
        self.assertFalse(_has_clicks(None))

    def test_real_button_click_is_detected(self):
        self.assertTrue(_has_clicks([0, 1, 0]))


if __name__ == "__main__":
    unittest.main()
