"""Toolkit-independent helpers for showing a feed as a table."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, replace
from typing import Any, Optional

from notion_feed_reader.markdown_text import expand_markdown, is_text_property, strip_markdown
from notion_feed_reader.models import Block, Entry, Feed, RichText, TreeNode

HOVER_MAX_BLOCKS = 40

# The empty page shown at start-up and after the app has cleared the previous feed.
START_TITLE = "Please select a feed to get started"
START_HINT = ("Choose a page or database under Guest workspaces or Workspaces on the left, open one from "
              "Recent, or paste a Notion link into the box above them.")


def display_entry(entry: Entry, interpret_markdown: bool = True, max_blocks: Optional[int] = None) -> Entry:
    """A copy of ``entry`` prepared for display: Markdown formatted, optionally shortened."""
    blocks = entry.blocks
    if blocks is not None and interpret_markdown:
        blocks = expand_markdown(blocks)
    if blocks is not None and max_blocks and len(blocks) > max_blocks:
        more = len(blocks) - max_blocks
        blocks = blocks[:max_blocks] + [Block(type="paragraph", rich_text=[
            RichText(f"… {more} more block(s). Select the note to read all of it.", italic=True)])]
    return replace(entry, blocks=blocks)


def refresh_label(node: TreeNode) -> str:
    """The sidebar menu item that loads one workspace (or teamspace, or page) again."""
    return {"workspace": "Refresh this workspace", "teamspace": "Refresh this teamspace"}.get(
        node.kind, "Refresh sub-pages")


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


def cell_display(feed: Feed, entry: Entry, column: int, interpret_markdown: bool = True) -> str:
    """Cell text as shown in the table: Markdown in text fields is reduced to clean plain text.

    A table cell is one line, so "## Fixes\\n- **Sync** bug" is shown as "Fixes · Sync bug";
    the preview, hover popup and exports show it fully formatted.
    """
    text = cell_text(feed, entry, column)
    if not interpret_markdown:
        return text
    cols = columns(feed)
    if column == 0 or (0 < column < len(cols) - 2 and is_text_property(feed.property_types.get(cols[column]))):
        return strip_markdown(text)
    return text


def field_display(feed: Feed, entry: Entry, name: str) -> str:
    """One field's value as a table cell shows it (one clean line)."""
    return cell_display(feed, entry, columns(feed).index(name)) if name in feed.property_names else ""


def sort_key(feed: Feed, entry: Entry, column: int, interpret_markdown: bool = True) -> Any:
    """Numbers sort numerically; everything else (including ISO dates) as the displayed text."""
    text = cell_display(feed, entry, column, interpret_markdown)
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


# --------------------------------------------------------------- field filters
# Notion property types (internal and official API spellings) -> filter kind.
_KIND_BY_TYPE = {
    "select": "choice", "status": "choice",
    "multi_select": "multi", "person": "multi", "people": "multi", "relation": "multi",
    "file": "multi", "files": "multi", "created_by": "choice", "last_edited_by": "choice",
    "date": "date", "created_time": "date", "last_edited_time": "date",
    "number": "number",
    "checkbox": "checkbox",
}

OPERATORS: dict[str, list[str]] = {
    "text": ["contains", "does not contain", "is", "is not", "is empty", "is not empty"],
    "choice": ["is", "is not", "is empty", "is not empty"],
    "multi": ["contains", "does not contain", "is empty", "is not empty"],
    "date": ["is", "is on or after", "is on or before", "is empty", "is not empty"],
    "number": ["=", "≠", ">", "≥", "<", "≤", "is empty", "is not empty"],
    "checkbox": ["is"],
}
NO_VALUE_OPERATORS = {"is empty", "is not empty"}
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass
class FieldFilter:
    field: str
    op: str
    value: str = ""

    @property
    def needs_value(self) -> bool:
        return self.op not in NO_VALUE_OPERATORS


def field_kind(feed: Feed, field: str) -> str:
    if field in ("Created", "Last edited") and field not in feed.property_types:
        return "date"
    return _KIND_BY_TYPE.get(feed.property_types.get(field, ""), "text")


def field_text(feed: Feed, entry: Entry, field: str) -> str:
    cols = columns(feed)
    return cell_text(feed, entry, cols.index(field)) if field in cols else ""


def split_multi(text: str) -> list[str]:
    return [v.strip() for v in text.split(",") if v.strip()]


def distinct_values(feed: Feed, field: str, limit: int = 200) -> list[str]:
    """Existing values of a field, for value pickers (multi-select values are split)."""
    kind = field_kind(feed, field)
    if kind == "checkbox":
        return ["Yes", "No"]
    if kind not in ("choice", "multi"):
        return []
    seen: dict[str, None] = {}
    for e in feed.entries:
        text = field_text(feed, e, field)
        for v in (split_multi(text) if kind == "multi" else [text.strip()]):
            if v:
                seen.setdefault(v, None)
    return sorted(seen, key=str.lower)[:limit]


def _date_range(text: str) -> Optional[tuple[str, str]]:
    found = _DATE.findall(text)
    if not found:
        return None
    return found[0], found[-1]


def _number(text: str) -> Optional[float]:
    try:
        return float(text.replace(",", "").strip())
    except ValueError:
        return None


def filter_matches(feed: Feed, entry: Entry, f: FieldFilter) -> bool:
    text = field_text(feed, entry, f.field).strip()
    if f.op == "is empty":
        return not text
    if f.op == "is not empty":
        return bool(text)
    value = f.value.strip()
    if not value:
        return True  # an unfinished filter does not hide anything
    kind = field_kind(feed, f.field)
    lt, lv = text.lower(), value.lower()

    if kind == "checkbox":
        return (lt == "yes") == (lv in ("yes", "true", "1", "checked"))
    if kind == "multi":
        has = lv in {v.lower() for v in split_multi(text)} or (lv in lt and "," not in value)
        return has if f.op == "contains" else not has
    if kind == "date":
        span, wanted = _date_range(text), _date_range(value)
        if not wanted:
            return True
        if not span:
            return False
        start, end = span
        if f.op == "is":
            return start <= wanted[0] <= end
        if f.op == "is on or after":
            return end >= wanted[0]
        if f.op == "is on or before":
            return start <= wanted[0]
    if kind == "number":
        a, b = _number(text), _number(value)
        if a is None or b is None:
            return False
        return {"=": a == b, "≠": a != b, ">": a > b, "≥": a >= b, "<": a < b, "≤": a <= b}.get(f.op, True)
    # text and choice
    if f.op == "contains":
        return lv in lt
    if f.op == "does not contain":
        return lv not in lt
    if f.op == "is":
        return lt == lv
    if f.op == "is not":
        return lt != lv
    return True


def passes(feed: Feed, entry: Entry, text: str, filters: list[FieldFilter]) -> bool:
    """Quick text filter AND every field filter."""
    return matches(feed, entry, text) and all(filter_matches(feed, entry, f) for f in filters)


def filters_to_json(filters: list[FieldFilter]) -> list[dict]:
    return [asdict(f) for f in filters]


def filters_from_json(feed: Feed, data: Any) -> list[FieldFilter]:
    """Restore saved filters, dropping any whose field no longer exists."""
    out = []
    for item in data if isinstance(data, list) else []:
        try:
            f = FieldFilter(**item)
        except TypeError:
            continue
        if f.field in columns(feed) and f.op in OPERATORS[field_kind(feed, f.field)]:
            out.append(f)
    return out
