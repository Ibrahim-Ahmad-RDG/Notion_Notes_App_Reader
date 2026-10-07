"""Record unexpected errors.

A windowed .exe has no console, so an uncaught exception would otherwise
vanish. Errors are appended to %APPDATA%/<STORAGE_ID>/error.log (never
containing credentials: only tracebacks) and shown to the user by the GUI.
"""
from __future__ import annotations

import os
import traceback
from datetime import datetime
from pathlib import Path

from notion_feed_reader import STORAGE_ID


def log_dir() -> Path:
    base = os.environ.get("APPDATA") or os.path.join(Path.home(), ".config")
    path = Path(base) / STORAGE_ID
    path.mkdir(parents=True, exist_ok=True)
    return path


LOG_FILE_NAME = "error.log"


def log_exception(exc_type, exc, tb) -> Path:
    path = log_dir() / LOG_FILE_NAME
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    try:
        if path.exists() and path.stat().st_size > 1_000_000:
            path.write_text("", encoding="utf-8")  # keep the log small
        with path.open("a", encoding="utf-8") as fh:
            fh.write(f"--- {datetime.now().isoformat(timespec='seconds')}\n{text}\n")
    except OSError:
        pass
    return path
