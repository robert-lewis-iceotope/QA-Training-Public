"""ShowScout 2 — a TV show discovery app powered by the TVmaze API.

Run:  python TV_Maze_v2/app.py   then open http://localhost:8052

The app is split into:
  layout.py     the page shell          callbacks.py  every callback
  views/        one module per page     components.py shared UI pieces
  services.py   pure data helpers       client.py / watch.py  TVmaze / TMDB
"""

from __future__ import annotations

import logging
import os

from dash import Dash

import callbacks  # noqa: F401 - importing registers the callbacks
from catalogue import catalogue
from config import FONTS
from layout import INDEX_STRING, build_layout
from watch import tmdb

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
if not tmdb.enabled:
    logging.getLogger(__name__).info(
        "TMDB_API_KEY is not set: show pages will list only a show's original streaming service. See README."
    )

app = Dash(
    __name__,
    title="ShowScout",
    update_title=None,
    suppress_callback_exceptions=True,
    external_stylesheets=[FONTS],
)
app.index_string = INDEX_STRING
app.layout = build_layout(tmdb.enabled)
server = app.server

if __name__ == "__main__":
    catalogue.ensure_started()  # load the charts from disk, or start building them in the background
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "8052")), debug=False)
