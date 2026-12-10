"""ShowScout Dash application factory and development entry point."""

from __future__ import annotations

from pathlib import Path

from dash import Dash

from .callbacks import register_callbacks
from .client import TVMazeClient
from .components import build_layout


def create_app(client: TVMazeClient | None = None) -> Dash:
    """Create and configure the ShowScout Dash application."""
    app = Dash(
        __name__,
        assets_folder=str(Path(__file__).with_name("assets")),
        suppress_callback_exceptions=True,
    )
    app.title = "ShowScout"
    app.layout = build_layout()
    register_callbacks(app, client or TVMazeClient())
    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8051, debug=False)
