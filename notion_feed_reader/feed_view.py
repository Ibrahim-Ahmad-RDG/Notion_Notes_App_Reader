"""Toolkit-independent helpers for showing a feed as a table."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Optional

from notion_feed_reader.markdown_text import expand_markdown
from notion_feed_reader.models import Block, Entry, Feed, RichText

HOVER_MAX_BLOCKS = 40


def display_entry(entry: Entry, interpret_markdown: bool = True, max_blocks: Optional[int] = None) -> Entry:
    """A copy of ``entry`` prepared for display: Markdown formatted, optionally shortened."""
    blocks = entry.blocks
    if blocks is not None and interpret_markdown:
        blocks = expand_markdown(blocks)
    if blocks is not None and max_blocks and len(blocks) > max_blocks:
        more = len(blocks) - max_blocks
        blocks = blocks[:max_blocks] + [Block(type="paragraph", rich_text=[
            RichText(f"… {more} more block(s). Select the release note to read all of it.", italic=True)])]
    return replace(entry, blocks=blocks)


def columns(feed: Feed) -> list[str]:
    return ["Title"] + feed.property_names + ["Created", "Last edited"]


def cell_text(feed: Feed, entry: Entry, column: int) -> str:
    cols = columns(feed)
    if column == 0:
        return entry.title
    if column == len(cols) - 2:
        return entry.created_time.strftime("%Y-%m-%d %H:%M") if entry.created_time else ""
    if column == len(cols) - 1:
        return entry.last_edited_time.strftime("%Y-%m-%d %H:%M") if entry.last_edited_time else ""
    return entry.properties.get(cols[column], "")


def sort_key(feed: Feed, entry: Entry, column: int) -> Any:
    """Numbers sort numerically; everything else (including ISO dates) as text."""
    text = cell_text(feed, entry, column)
    if feed.property_types.get(columns(feed)[column]) == "number":
        try:
            return (0, float(text), "")
        except ValueError:
            return (1, 0.0, text.lower())
    return (0, 0.0, text.lower())


def default_sort_column(feed: Feed) -> int:
    """Prefer a date property such as 'Release date', else 'Created'."""
    cols = columns(feed)
    for i, name in enumerate(cols[1:-2], start=1):
        if feed.property_types.get(name) == "date":
            return i
    return len(cols) - 2


def matches(feed: Feed, entry: Entry, text: str) -> bool:
    needle = text.strip().lower()
    if not needle:
        return True
    return any(needle in cell_text(feed, entry, c).lower() for c in range(len(columns(feed))))
