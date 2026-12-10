"""Entry point for ShowScout."""

from .app import app


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8051, debug=False)
