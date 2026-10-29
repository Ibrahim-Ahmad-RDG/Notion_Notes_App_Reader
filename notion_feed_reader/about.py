"""What the About window says, shared by both editions."""
from __future__ import annotations

import sys

from notion_feed_reader import APP_NAME, __version__, auth

DESCRIPTION = ("Read, write and export your Notion pages and databases, including workspaces you are a "
               "guest in.")

# (icon in icon_shapes, title, one line)
FEATURES = [
    ("page", "Read", "Cards, tables and pictures; hover to preview"),
    ("edit", "Write", "Edit notes and add new ones, with pictures"),
    ("export", "Export", "Markdown, HTML or Word"),
    ("history", "Change logs", "What changed between refreshes, and who changed it"),
    ("offline", "Offline", "Saved copies to read without a connection"),
]


def version_line(edition: str) -> str:
    return f"Version {__version__} · {edition}"


def details(account: str, settings_path: str, toolkit: str) -> list[tuple[str, str]]:
    """(name, value) rows: who is signed in, where the settings are, what the app runs on."""
    name, email = auth.split_account(account)
    signed_in = " · ".join(filter(None, [name, email])) or "Not signed in"
    return [("Signed in", signed_in), ("Settings", settings_path),
            ("Built with", f"Python {sys.version.split()[0]} · {toolkit}")]


def details_text(edition: str, rows: list[tuple[str, str]]) -> str:
    """The details as plain text, for Copy details (to paste into a bug report)."""
    return "\n".join([f"{APP_NAME} {version_line(edition)}"] + [f"{k}: {v}" for k, v in rows])
