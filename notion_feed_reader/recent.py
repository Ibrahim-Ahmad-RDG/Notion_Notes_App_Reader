"""Recently opened pages and databases, shared by both editions.

Each item remembers the page/database, the workspace it belongs to and when
it was last opened. The GUIs show them like the Workspaces tree: grouped under
their workspace. Pinned items stay at the top and are never dropped; the rest
keep the most recent MAX_UNPINNED.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

MAX_UNPINNED = 15
UNKNOWN_WORKSPACE = "Other pages"


@dataclass
class RecentItem:
    url: str
    title: str = ""
    workspace: str = ""
    workspace_id: str = ""
    is_guest: bool = False
    kind: str = ""            # "database" or "page" when known
    icon: str = ""
    opened_at: float = field(default_factory=time.time)
    pinned: bool = False

    @property
    def label(self) -> str:
        return self.title or self.url

    @property
    def group_key(self) -> str:
        return self.workspace_id or self.workspace or UNKNOWN_WORKSPACE


@dataclass
class WorkspaceGroup:
    key: str
    name: str
    is_guest: bool
    items: list[RecentItem]

    @property
    def icon(self) -> str:
        return "📁" if self.key == UNKNOWN_WORKSPACE else "🏢"


class RecentList:
    def __init__(self, items: Optional[list[RecentItem]] = None, limit: Optional[int] = None) -> None:
        self.limit = limit or MAX_UNPINNED  # unpinned items kept
        self.items: list[RecentItem] = []
        for item in items or []:
            if item.url and not self.find(item.url):
                self.items.append(item)
        self._order(trim=True)

    # ------------------------------------------------------------ queries
    def find(self, url: str) -> Optional[RecentItem]:
        return next((i for i in self.items if i.url == url), None)

    def __iter__(self):
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)

    def groups(self) -> list[WorkspaceGroup]:
        """Items grouped by workspace, like the Workspaces tree.

        Workspaces with pinned items come first, then by their most recent item;
        within a workspace, pinned items first, then most recently opened.
        """
        groups: dict[str, WorkspaceGroup] = {}
        for item in self.items:  # already pinned-first, newest-first
            g = groups.get(item.group_key)
            if g is None:
                g = groups[item.group_key] = WorkspaceGroup(
                    item.group_key, item.workspace or UNKNOWN_WORKSPACE, item.is_guest, [])
            g.items.append(item)
            g.is_guest = g.is_guest or item.is_guest
            if item.workspace and g.name == UNKNOWN_WORKSPACE:
                g.name = item.workspace
        return list(groups.values())

    # ------------------------------------------------------------ changes
    def touch(self, url: str, title: str = "", workspace: str = "", kind: str = "",
              when: Optional[float] = None, workspace_id: str = "", is_guest: Optional[bool] = None,
              icon: str = "") -> RecentItem:
        """Record that ``url`` was opened now, keeping earlier details that are not given again."""
        item = self.find(url)
        if item is None:
            item = RecentItem(url=url)
            self.items.append(item)
        item.title = title or item.title
        item.workspace = workspace or item.workspace
        item.workspace_id = workspace_id or item.workspace_id
        item.kind = kind or item.kind
        item.icon = icon or item.icon
        if is_guest is not None:
            item.is_guest = is_guest
        item.opened_at = time.time() if when is None else when
        self._order(trim=True)
        return item

    def toggle_pin(self, url: str) -> None:
        item = self.find(url)
        if item:
            item.pinned = not item.pinned
            self._order()

    def remove(self, url: str) -> None:
        self.items = [i for i in self.items if i.url != url]

    def clear_unpinned(self) -> None:
        self.items = [i for i in self.items if i.pinned]

    def set_limit(self, limit: int) -> None:
        """Change how many unpinned items are kept (trims immediately if lowered)."""
        self.limit = max(1, int(limit))
        self._order(trim=True)

    def _order(self, trim: bool = False) -> None:
        pinned = sorted((i for i in self.items if i.pinned), key=lambda i: -i.opened_at)
        others = sorted((i for i in self.items if not i.pinned), key=lambda i: -i.opened_at)
        self.items = pinned + (others[:self.limit] if trim else others)

    # -------------------------------------------------------- persistence
    def to_json(self) -> list[dict]:
        return [asdict(i) for i in self.items]

    @classmethod
    def from_json(cls, data: Any, limit: Optional[int] = None) -> "RecentList":
        """Load saved items; also accepts the older [{"title", "url"}] format."""
        items: list[RecentItem] = []
        for n, raw in enumerate(data if isinstance(data, list) else []):
            if not isinstance(raw, dict) or not raw.get("url"):
                continue
            known = {k: v for k, v in raw.items() if k in RecentItem.__dataclass_fields__}
            # Old format had no times: keep its order, and show no "opened … ago" for it.
            known.setdefault("opened_at", -float(n))
            try:
                items.append(RecentItem(**known))
            except TypeError:
                continue
        return cls(items, limit)


def relative_time(when: float, now: Optional[float] = None) -> str:
    """'just now', '5 min ago', '3 h ago', 'yesterday', '4 days ago', a date, or '' if unknown."""
    if when <= 0:
        return ""
    seconds = max(0, (time.time() if now is None else now) - when)
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)} h ago"
    days = int(seconds // 86400)
    if days == 1:
        return "yesterday"
    if days < 7:
        return f"{days} days ago"
    return time.strftime("%d %b %Y", time.localtime(when))


def short_time(when: float, now: Optional[float] = None) -> str:
    """The sidebar's compact form: 'just now', '5m ago', '3h ago', 'yesterday', '4d ago', '12 Nov' (this
    year) or '12 Nov 25', or '' if unknown. ``relative_time`` gives the full form, for the tooltip."""
    if when <= 0:
        return ""
    now = time.time() if now is None else now
    seconds = max(0, now - when)
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)}m ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)}h ago"
    days = int(seconds // 86400)
    if days == 1:
        return "yesterday"
    if days < 7:
        return f"{days}d ago"
    then = time.localtime(when)
    same_year = then.tm_year == time.localtime(now).tm_year
    return time.strftime("%d %b" if same_year else "%d %b %y", then).lstrip("0")
