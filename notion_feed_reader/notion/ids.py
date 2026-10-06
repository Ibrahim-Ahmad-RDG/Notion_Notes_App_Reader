"""Helpers for Notion IDs and URLs."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional

_HEX32 = re.compile(r"([0-9a-fA-F]{32})")
_UUID = re.compile(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})")


def to_uuid(value: str) -> str:
    """Normalise a 32-hex id or a dashed uuid to the dashed form."""
    raw = value.replace("-", "").lower()
    if len(raw) != 32 or not re.fullmatch(r"[0-9a-f]{32}", raw):
        raise ValueError(f"Not a Notion id: {value!r}")
    return f"{raw[0:8]}-{raw[8:12]}-{raw[12:16]}-{raw[16:20]}-{raw[20:32]}"


def extract_id(text: str) -> Optional[str]:
    """Pull a page/database id out of a Notion URL or a bare id.

    Handles URLs such as
      https://www.notion.so/workspace/Release-Notes-1a2b...?v=...
      https://altodata.notion.site/1a2b...?pvs=4
      https://www.notion.so/1a2b...#5c6d...   (block anchor -> page id is used)
    """
    text = text.strip()
    if not text:
        return None
    # Prefer the path segment, ignoring ?v= view ids and #block anchors.
    path = re.split(r"[?#]", text, maxsplit=1)[0]
    for source in (path, text):
        m = _UUID.search(source)
        if m:
            return to_uuid(m.group(1))
        matches = _HEX32.findall(source)
        if matches:
            return to_uuid(matches[-1])
    return None


def page_url(page_id: str) -> str:
    return f"https://www.notion.so/{page_id.replace('-', '')}"


def from_millis(ms) -> Optional[datetime]:
    try:
        return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc)
    except (TypeError, ValueError, OSError):
        return None


def from_iso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
