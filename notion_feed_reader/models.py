"""Backend-neutral data model.

Both Notion back ends (the internal web API used after a browser login, and the
official public API used with an integration token) convert what they fetch into
these classes. The exporters only depend on this module.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class RichText:
    text: str
    bold: bool = False
    italic: bool = False
    strike: bool = False
    underline: bool = False
    code: bool = False
    href: Optional[str] = None

    @property
    def plain(self) -> str:
        return self.text


def plain_text(parts: list[RichText]) -> str:
    return "".join(p.text for p in parts)


@dataclass
class Block:
    """A content block.

    type is one of: paragraph, heading_1, heading_2, heading_3,
    bulleted_list_item, numbered_list_item, to_do, toggle, quote, callout,
    code, divider, image, bookmark, embed, file, equation, table, child_page,
    child_database, unsupported.
    """

    type: str
    rich_text: list[RichText] = field(default_factory=list)
    children: list["Block"] = field(default_factory=list)
    checked: bool = False
    language: str = ""
    url: str = ""
    caption: list[RichText] = field(default_factory=list)
    icon: str = ""
    # For tables: each row is a list of cells, each cell a list of RichText.
    rows: list[list[list[RichText]]] = field(default_factory=list)
    has_header_row: bool = False


@dataclass
class Entry:
    """One note: a database row or a child page."""

    id: str
    title: str
    url: str = ""
    # Ordered property name -> display value (already flattened to text).
    properties: dict[str, str] = field(default_factory=dict)
    # Property name -> Notion property type (date, select, ...).
    property_types: dict[str, str] = field(default_factory=dict)
    # Text properties (e.g. "Description") with their formatting kept, for rich display.
    rich_properties: dict[str, list[RichText]] = field(default_factory=dict)
    created_time: Optional[datetime] = None
    last_edited_time: Optional[datetime] = None
    created_by: str = ""        # people's names, when Notion shares them
    last_edited_by: str = ""
    blocks: Optional[list[Block]] = None  # None = body not fetched yet

    @property
    def body_loaded(self) -> bool:
        return self.blocks is not None


@dataclass
class Feed:
    """A collection of entries loaded from one Notion page or database."""

    id: str
    title: str
    url: str = ""
    property_names: list[str] = field(default_factory=list)
    property_types: dict[str, str] = field(default_factory=dict)
    # Field name -> the database's options (select, status, multi-select), for the note editor.
    property_options: dict[str, list[str]] = field(default_factory=dict)
    entries: list[Entry] = field(default_factory=list)
    kind: str = ""            # "database" or "page"
    workspace: str = ""       # workspace name, when known
    workspace_id: str = ""
    saved_at: str = ""        # set when this is the offline copy (ISO time it was saved)


@dataclass
class TreeNode:
    """An item in the workspace browser (workspace, page or database)."""

    id: str
    title: str
    kind: str  # "workspace", "teamspace", "page", "database"
    icon: str = ""
    space_id: str = ""
    is_guest: bool = False
    has_children: bool = True
    last_edited_by: str = ""  # name, when known (pages and databases)
