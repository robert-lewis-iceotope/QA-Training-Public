"""Shared test helpers: saved ESPN responses and a fake HTTP session.

Tests never use the network. tests/fixtures holds real responses captured on
17 December 2026; see tests/fixtures/README.md for what each one shows.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest import mock

import requests

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_fixture(name: str) -> dict[str, Any]:
    """The decoded JSON of tests/fixtures/<name>."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def fake_session(payload: Any = None, status: int = 200, error: Exception | None = None) -> mock.Mock:
    """A requests.Session stand-in whose get() returns `payload` with `status`, or raises `error`."""
    session = mock.Mock(spec=requests.Session)
    session.headers = {}
    if error is not None:
        session.get.side_effect = error
        return session
    response = mock.Mock(status_code=status)
    if isinstance(payload, Exception):
        response.json.side_effect = payload
    else:
        response.json.return_value = payload
    session.get.return_value = response
    return session
