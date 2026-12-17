"""Where log messages go.

Modules never configure logging themselves. Each one creates its own logger
with `log = logging.getLogger(__name__)` and calls log.info(...) and so on;
cricket_monitor.py calls configure_logging(), and that decides where the
messages end up: the console, plus the log file once settings are known.
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .errors import OutputError

FILE_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"
CONSOLE_FORMAT = "%(levelname)s: %(message)s"
CONSOLE_LEVEL = logging.WARNING  # the console shows problems; the log file has everything
MAX_LOG_BYTES = 1_000_000  # start a new file after about 1 MB...
LOG_BACKUPS = 3  # ...and keep automation.log.1 to .3

_MARK = "_cricscores_handler"  # tags the handlers this module added


def configure_logging(log_file: Path | None = None, level: str = "INFO") -> None:
    """Send warnings and errors to the console and, if `log_file` is given, every
    message from `level` up to that file.

    Safe to call more than once: each call replaces the handlers the previous
    call added, so main() can start with the console only and add the file
    once the settings say where it goes. If the log file can't be opened,
    OutputError is raised and the previous handlers stay in place, so the
    error itself can still be shown.
    """
    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(logging.Formatter(CONSOLE_FORMAT))
    console.setLevel(CONSOLE_LEVEL)
    handlers: list[logging.Handler] = [console]

    if log_file is not None:
        try:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                log_file, maxBytes=MAX_LOG_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8"
            )
        except OSError as exc:
            raise OutputError(f"Can't open the log file {log_file}: {exc.strerror or exc}") from exc
        file_handler.setFormatter(logging.Formatter(FILE_FORMAT))
        handlers.append(file_handler)

    stop_logging()
    root = logging.getLogger()
    for handler in handlers:
        setattr(handler, _MARK, True)
        root.addHandler(handler)
    root.setLevel(level.upper())
    # requests' connection pool logs every connection at DEBUG; keep it quieter.
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def stop_logging() -> None:
    """Remove and close the handlers configure_logging added (this releases the log file)."""
    root = logging.getLogger()
    for handler in [h for h in root.handlers if getattr(h, _MARK, False)]:
        root.removeHandler(handler)
        handler.close()
