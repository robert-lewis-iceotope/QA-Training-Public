"""Central configuration for ShowScout.

Every constant the app uses lives here, grouped by the module that uses it.
Change values in this file rather than in the modules themselves.
"""

from __future__ import annotations

import os
from pathlib import Path


def _load_env_file(path: Path) -> None:
    """Load KEY=VALUE lines from a local, git-ignored .env file into os.environ.

    Real environment variables win, so this never overrides one already set.
    """
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file(Path(__file__).resolve().parent / ".env")

# ---------------------------------------------------------------------------
# TVmaze API client (client.py)
# ---------------------------------------------------------------------------
API_ROOT = "https://api.tvmaze.com"
USER_AGENT = "ShowScout/2.0 (training project)"
CACHE_TTL_SECONDS = 60 * 60
TIMEOUT_SECONDS = 6
MAX_RETRIES = 3

# Client-side rate limit: stay under TVmaze's 20 calls / 10 seconds.
RATE_LIMIT_MAX_CALLS = 18
RATE_LIMIT_WINDOW_SECONDS = 10.0
# Base delay for exponential back-off on HTTP 429 / 5xx.
BACKOFF_SECONDS = 0.75

# Everything the show page needs, fetched in a single request.
PROFILE_EMBEDS = (
    "episodes",
    "cast",
    "crew",
    "seasons",
    "images",
    "akas",
    "nextepisode",
    "previousepisode",
)
SUMMARY_EMBEDS = ("nextepisode", "previousepisode")

# ---------------------------------------------------------------------------
# Where to watch: TMDB watch providers (watch.py)
# ---------------------------------------------------------------------------
# Optional. Get a free key at https://www.themoviedb.org/settings/api and set
# it in the TMDB_API_KEY environment variable, or as TMDB_API_KEY=... in a
# git-ignored TV_Maze_v2/.env file. Either the v3 "API key" or the
# v4 "API read access token" works. Without one, the show page falls back to
# the streaming service TVmaze lists as the show's original home.
TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "")
TMDB_API_ROOT = "https://api.themoviedb.org/3"
TMDB_LOGO_ROOT = "https://image.tmdb.org/t/p/w92"
# (connect, read) timeout: short, because this data is optional.
TMDB_TIMEOUT_SECONDS = (3.05, 5)
# After a TMDB failure, skip it for this long instead of retrying every page view.
TMDB_FAILURE_COOLDOWN_SECONDS = 5 * 60
TMDB_CACHE_MAX_ENTRIES = 2000
WATCH_REGION = "GB"
WATCH_REGION_LABEL = "the UK"
# Provider groups shown on the card, in order: (label, TMDB offer types).
WATCH_GROUPS = (
    ("Stream", ("flatrate",)),
    ("Free", ("free", "ads")),
    ("Rent", ("rent",)),
    ("Buy", ("buy",)),
)

# ---------------------------------------------------------------------------
# Dash app (app.py, callbacks.py)
# ---------------------------------------------------------------------------
FONTS = "https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,600;12..96,800&family=Inter:wght@400;500;600;700&display=swap"
MAX_RECENT = 8
MAX_VIEWED = 16

# ---------------------------------------------------------------------------
# Page views (views/)
# ---------------------------------------------------------------------------
COUNTRIES = [
    ("GB", "United Kingdom"), ("US", "United States"), ("CA", "Canada"), ("AU", "Australia"),
    ("IE", "Ireland"), ("NZ", "New Zealand"), ("DE", "Germany"), ("FR", "France"),
    ("NL", "Netherlands"), ("JP", "Japan"),
]
COUNTRY_NAMES = dict(COUNTRIES)
FEATURED_SEARCHES = ["Severance", "Breaking Bad", "The Office", "Blue Planet", "Slow Horses", "The Bear"]
TABS = [("overview", "Overview"), ("episodes", "Episodes"), ("cast", "Cast & crew"), ("gallery", "Gallery")]

# ---------------------------------------------------------------------------
# Charts (charts.py)
# ---------------------------------------------------------------------------
SERIES = ["#338ced", "#e76624"]
BLUE_RAMP = [
    [0.0, "#cce3fd"],
    [0.25, "#84b9f3"],
    [0.5, "#338ced"],
    [0.75, "#1b64be"],
    [1.0, "#0e3d7e"],
]
TEXT = "#8d93a0"
GRID = "rgba(141,147,160,0.16)"
GRAPH_CONFIG = {"displayModeBar": False, "responsive": True}

# ---------------------------------------------------------------------------
# Automated test run (test.py)
# ---------------------------------------------------------------------------
# The search the test run performs, and the lowest TVmaze rating (0-10) a
# show may have to count as a result.
TEST_SEARCH_TERM = "Severance"
TEST_MIN_RATING = 7.0
# Where test.py saves its report. Set TEST_RESULTS_DIR in .env to save
# somewhere else (for example a synced SharePoint folder).
TEST_RESULTS_DIR = os.environ.get("TEST_RESULTS_DIR", str(Path(__file__).resolve().parent / "test_results"))
# Optional: the HTTP trigger URL of the Power Automate flow. When set, test.py
# calls it after saving the report and checks the response.
POWER_AUTOMATE_FLOW_URL = os.environ.get("POWER_AUTOMATE_FLOW_URL", "")
