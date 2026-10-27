"""Workspace change logs.

Each time the workspaces are refreshed, a snapshot of every workspace (its
pages and databases, and the rows of those databases) is compared with the
snapshot from the previous refresh. When something changed, a Markdown log is
written per workspace, named so it is easy to find:

    Change log - Acme Corp (guest) - 2026-10-08 14-32-05.md

Loading or reloading a page or database does the same for that one feed:

    Change log - Acme Corp (guest) · Release Notes - 2026-10-08 14-35-10.md

Snapshots are kept in the app data folder, per account; logs go to a folder
the user picks. Logs say who made each change when Notion shares it.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from notion_feed_reader.export import safe_filename
from notion_feed_reader.export.markdown import blocks_to_md
from notion_feed_reader.feed_view import cell_display, columns
from notion_feed_reader.markdown_text import strip_markdown
from notion_feed_reader.models import TreeNode

MAX_ITEMS = 300           # pages/databases per workspace
MAX_DATABASES = 25        # databases whose rows are tracked, per workspace
LEGACY_MAX_VALUE_CHARS = 120  # before v1.16.2 snapshots cut values to this length, ending in "…"
INLINE_VALUE_CHARS = 80       # longer values get their own lines in the log
MAX_CONTENT_FETCHES = 150     # notes whose page content is downloaded per database per check (the rest next time)
TIMESTAMP = "%Y-%m-%d %H-%M-%S"
LOG_NAME = re.compile(r"^Change log - (?P<workspace>.+) - (?P<stamp>\d{4}-\d{2}-\d{2} \d{2}-\d{2}-\d{2})(?: \(\d+\))?\.md$")


def default_log_dir() -> Path:
    return Path.home() / "Documents" / "Notion Notes Reader" / "Change logs"


def workspace_label(node: TreeNode) -> str:
    return node.title + (" (guest)" if node.is_guest else "")


def snapshot_store(app_data: Path, account: str) -> "SnapshotStore":
    """The snapshots of one account (so switching accounts never reports the other's workspaces as removed)."""
    key = hashlib.sha1(account.strip().lower().encode("utf-8")).hexdigest()[:12] if account.strip() else "default"
    return SnapshotStore(app_data / "snapshots" / key)


class LockedSource:
    """Wraps a Notion client so each call takes ``lock`` on its own.

    A change-log check makes many calls; holding the lock per call instead of for
    the whole check lets the user keep browsing while it runs.
    """

    def __init__(self, source, lock: threading.Lock) -> None:
        self._source, self._lock = source, lock

    def list_children(self, node):
        with self._lock:
            return self._source.list_children(node)

    def load_feed(self, target_id: str):
        with self._lock:
            return self._source.load_feed(target_id)

    def load_body(self, entry):
        with self._lock:
            return self._source.load_body(entry)


# ----------------------------------------------------------------- snapshot
@dataclass
class Snapshot:
    workspace_id: str
    workspace: str              # display name, e.g. "Acme Corp (guest)"
    taken_at: str               # ISO timestamp
    items: dict[str, dict] = field(default_factory=dict)      # id -> {title, kind}
    databases: dict[str, dict] = field(default_factory=dict)  # id -> {title, rows: {id: {title, edited, fields}}}
    checked_by: str = ""        # the signed-in account that took the snapshot (shown in the log)

    def to_json(self) -> dict:
        return {"workspace_id": self.workspace_id, "workspace": self.workspace, "taken_at": self.taken_at,
                "items": self.items, "databases": self.databases, "checked_by": self.checked_by}

    @classmethod
    def from_json(cls, data: dict) -> "Snapshot":
        return cls(data["workspace_id"], data.get("workspace", ""), data.get("taken_at", ""),
                   data.get("items", {}), data.get("databases", {}), data.get("checked_by", ""))


def _value(value: str) -> str:
    """A field's full text, as one line without Markdown syntax (nothing is cut off)."""
    return " ".join(strip_markdown(value or "").split())


def _same(old: str, new: str) -> bool:
    """Equal values; also a pre-v1.16.2 snapshot value that was cut off where the full text continues."""
    if old == new:
        return True
    if len(old) == LEGACY_MAX_VALUE_CHARS and old.endswith("…") and len(new) > len(old):
        return new.startswith(old[:-1])
    return False


def _rows(feed) -> dict[str, dict]:
    """A loaded feed's rows: title, last edited and the database's own field values."""
    names = columns(feed)[1:-2]
    return {
        e.id: {
            "title": e.title,
            "edited": e.last_edited_time.isoformat(timespec="minutes") if e.last_edited_time else "",
            "by": e.last_edited_by,
            "created_by": e.created_by,
            "fields": {n: _value(cell_display(feed, e, i + 1)) for i, n in enumerate(names)},
        }
        for e in feed.entries
    }


def page_text(blocks) -> str:
    """A note's page content as Markdown text (what the log shows in full)."""
    return blocks_to_md(blocks or []).strip()


def fill_contents(source, feed, rows: dict[str, dict], previous: Optional[dict] = None,
                  cancelled: Callable[[], bool] = lambda: False) -> None:
    """Add each note's page content ("content") to ``rows``.

    Only new notes and notes edited since ``previous`` (the last snapshot's rows) are downloaded;
    the others keep the text saved last time. A note that cannot be read is left without content
    (it is then not compared), and at most MAX_CONTENT_FETCHES are downloaded per check.
    """
    previous = previous or {}
    fetched = 0
    for entry in feed.entries:
        row, prev = rows.get(entry.id), previous.get(entry.id)
        if row is None:
            continue
        if prev and "content" in prev and prev.get("edited") == row.get("edited"):
            row["content"] = prev["content"]
            continue
        if entry.blocks is None and (fetched >= MAX_CONTENT_FETCHES or cancelled()):
            continue
        try:
            blocks = entry.blocks if entry.blocks is not None else source.load_body(entry)
        except Exception:  # one unreadable note must not stop the check
            continue
        fetched += entry.blocks is None
        row["content"] = page_text(blocks)


def take_snapshot(source, workspace: TreeNode, include_rows: bool = True,
                  cancelled: Callable[[], bool] = lambda: False, previous: Optional["Snapshot"] = None,
                  include_content: bool = True) -> Snapshot:
    """What a workspace contains now: its pages/databases (and teamspace contents) and database rows."""
    snap = Snapshot(workspace.id, workspace_label(workspace), datetime.now().isoformat(timespec="seconds"))
    nodes: list[TreeNode] = []
    for node in source.list_children(workspace):
        if node.kind == "teamspace":
            nodes.extend(source.list_children(node))
        else:
            nodes.append(node)
    for node in nodes[:MAX_ITEMS]:
        snap.items[node.id] = {"title": node.title, "kind": node.kind, "by": node.last_edited_by}
    if include_rows:
        for node in [n for n in nodes if n.kind == "database"][:MAX_DATABASES]:
            if cancelled():
                break
            try:
                feed = source.load_feed(node.id)
            except Exception:  # one unreadable database must not stop the rest
                continue
            rows = _rows(feed)
            if include_content:
                before = (previous.databases.get(node.id) or {}).get("rows") if previous else None
                fill_contents(source, feed, rows, before, cancelled)
            snap.databases[node.id] = {"title": node.title, "rows": rows}
    return snap


# Before v1.16.1 a field linking to a page that had not been opened yet read "Untitled page". Snapshots
# taken then must not turn the real titles, now shown, into a flood of "edits".
LEGACY_LINK_PLACEHOLDER = "Untitled page"

FEED_SEPARATOR = " · "  # "Workspace · Database" in feed log names


def feed_label(feed, workspace: str = "") -> str:
    return f"{workspace}{FEED_SEPARATOR}{feed.title}" if workspace else feed.title


def feed_snapshot(feed, workspace: str = "") -> Snapshot:
    """Snapshot of one loaded page or database (no extra downloads: the rows are already loaded)."""
    return Snapshot(f"feed-{feed.id}", feed_label(feed, workspace), datetime.now().isoformat(timespec="seconds"),
                    databases={feed.id: {"title": feed.title, "rows": _rows(feed)}})


# -------------------------------------------------------------------- diff
@dataclass
class Changes:
    added: list[dict] = field(default_factory=list)      # {title, kind, by}
    removed: list[dict] = field(default_factory=list)
    renamed: list[tuple[str, str, str, str]] = field(default_factory=list)  # (kind, old, new, by)
    databases: dict[str, dict] = field(default_factory=dict)  # title -> {added, removed, renamed, edited}

    @property
    def empty(self) -> bool:
        return not (self.added or self.removed or self.renamed or any(
            d["added"] or d["removed"] or d["renamed"] or d["edited"] for d in self.databases.values()))

    def counts(self) -> dict[str, int]:
        rows = {k: sum(len(d[k]) for d in self.databases.values()) for k in ("added", "removed", "renamed", "edited")}
        return {"items added": len(self.added), "items removed": len(self.removed),
                "items renamed": len(self.renamed), "notes added": rows["added"], "notes removed": rows["removed"],
                "notes renamed": rows["renamed"], "notes edited": rows["edited"]}

    def unattributed(self) -> int:
        """Additions, renames and edits without a name (removals are never attributed)."""
        missing = sum(1 for i in self.added if not i.get("by")) + sum(1 for r in self.renamed if not r[3])
        for d in self.databases.values():
            missing += sum(1 for r in d["added"] if not (r.get("created_by") or r.get("by")))
            missing += sum(1 for r in d["renamed"] if not r[2]) + sum(1 for r in d["edited"] if not r.get("by"))
        return missing

    def people(self) -> dict[str, int]:
        """Who made the changes (Notion's "last edited by"), with how many each; removals have no editor."""
        names: list[str] = [i.get("by", "") for i in self.added] + [r[3] for r in self.renamed]
        for d in self.databases.values():
            names += [r.get("created_by") or r.get("by", "") for r in d["added"]]
            names += [r[2] for r in d["renamed"]] + [r.get("by", "") for r in d["edited"]]
        counts: dict[str, int] = {}
        for name in filter(None, names):
            counts[name] = counts.get(name, 0) + 1
        return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower())))


def compare(old: Snapshot, new: Snapshot) -> Changes:
    ch = Changes()
    for iid, item in new.items.items():
        before = old.items.get(iid)
        if before is None:
            ch.added.append(item)
        elif before["title"] != item["title"]:
            ch.renamed.append((item["kind"], before["title"], item["title"], item.get("by", "")))
    ch.removed = [item for iid, item in old.items.items() if iid not in new.items]

    for did, db in new.databases.items():
        before = old.databases.get(did)
        if before is None:
            continue  # a new database: reported as an added item, its rows form the baseline
        result = {"added": [], "removed": [], "renamed": [], "edited": []}
        old_rows, new_rows = before["rows"], db["rows"]
        for rid, row in new_rows.items():
            prev = old_rows.get(rid)
            if prev is None:
                result["added"].append(row)
                continue
            if prev["title"] != row["title"]:
                result["renamed"].append((prev["title"], row["title"], row.get("by", "")))
            diffs = [(name, prev["fields"].get(name, ""), value) for name, value in row["fields"].items()
                     if not _same(prev["fields"].get(name, ""), value)
                     and LEGACY_LINK_PLACEHOLDER not in prev["fields"].get(name, "")]
            content = None
            if "content" in prev and "content" in row and prev["content"] != row["content"]:
                content = (prev["content"], row["content"])
            if diffs or content or (row["edited"] and prev["edited"] != row["edited"]):
                result["edited"].append({"title": row["title"], "edited": row["edited"], "fields": diffs,
                                         "by": row.get("by", ""), "content": content,
                                         "content_known": "content" in prev and "content" in row})
        result["removed"] = [row for rid, row in old_rows.items() if rid not in new_rows]
        ch.databases[db["title"]] = result
    return ch


# --------------------------------------------------------------- rendering
def _when(iso: str) -> str:
    return iso.replace("T", " ")[:16] if iso else ""


def _count(n: int, label: str) -> str:
    """e.g. (1, "notes added") -> "1 note added"; (3, "items removed") -> "3 pages and databases removed"."""
    noun, verb = label.split(" ", 1)
    one, many = {"items": ("page or database", "pages and databases"), "notes": ("note", "notes")}[noun]
    return f"{n} {one if n == 1 else many} {verb}"


def _checked(snap: "Snapshot") -> str:
    return f" Checked by {snap.checked_by}." if snap.checked_by else ""


def _by(name: str) -> str:
    return f" by {name}" if name else ""


def _kind(kind: str) -> str:
    return {"database": "database", "page": "page"}.get(kind, kind)


def render_changes(old: Snapshot, new: Snapshot, ch: Changes) -> str:
    event = "load" if new.workspace_id.startswith("feed-") else "refresh"
    lines = [f"# Change log: {new.workspace}", "",
             f"_{event.capitalize()}ed {_when(new.taken_at)}, compared with the {event} of {_when(old.taken_at)}."
             f"{_checked(new)}_",
             ""]
    if ch.empty:
        lines += [f"No changes since the last {event}.", ""]
        return "\n".join(lines)
    summary = [_count(n, label) for label, n in ch.counts().items() if n]
    lines += ["## Summary", "", "- " + "\n- ".join(summary), ""]
    people = ch.people()
    if people:
        lines += ["**Changed by:** " + ", ".join(f"{name} ({n})" for name, n in people.items()), ""]
    if ch.unattributed():
        lines += [f"_Notion did not share who made {ch.unattributed()} of these changes._", ""]
    if ch.added or ch.removed or ch.renamed:
        lines += ["## Pages and databases", ""]
        lines += [f"- ➕ Added {_kind(i['kind'])} **{i['title']}**{_by(i.get('by', ''))}" for i in ch.added]
        lines += [f"- ➖ Removed {_kind(i['kind'])} **{i['title']}**" for i in ch.removed]
        lines += [f"- ✏️ Renamed {_kind(k)} **{a}** → **{b}**{_by(by)}" for k, a, b, by in ch.renamed]
        lines.append("")
    for title, d in ch.databases.items():
        if not (d["added"] or d["removed"] or d["renamed"] or d["edited"]):
            continue
        lines += [f"## {title}", ""]
        contents: list[tuple[str, str, Optional[str], str]] = []  # (title, label, before, after)
        for row in d["added"]:
            if row.get("content"):
                contents.append((row["title"], "new note", None, row["content"]))
            facts = [(k, v) for k, v in row["fields"].items() if v]
            head = f"- ➕ New: **{row['title']}**{_by(row.get('created_by') or row.get('by', ''))}"
            if any(len(v) > INLINE_VALUE_CHARS for _, v in facts):
                lines.append(head)  # long values: one field per line, in full
                lines += [f"  - {k}: {v}" for k, v in facts]
            else:
                lines.append(head + (" (" + "; ".join(f"{k}: {v}" for k, v in facts) + ")" if facts else ""))
        for row in d["edited"]:
            when = _by(row.get("by", "")) + (f" (last edited {_when(row['edited'])})" if row["edited"] else "")
            content = row.get("content")
            if content:
                contents.append((row["title"], "page content changed", content[0], content[1]))
            if row["fields"] or content:
                lines.append(f"- ✏️ Edited: **{row['title']}**{when}")
                for name, old, new in row["fields"]:
                    if len(old) > INLINE_VALUE_CHARS or len(new) > INLINE_VALUE_CHARS:
                        lines += [f"  - {name} changed:", f"    - Before: {old or '(empty)'}",
                                  f"    - After: {new or '(empty)'}"]
                    else:
                        lines.append(f"  - {name}: {old or '(empty)'} → {new or '(empty)'}")
                if content:
                    lines.append("  - Page content changed: the full text is below")
            elif row.get("content_known"):
                lines.append(f"- ✏️ Edited: **{row['title']}**{when}: no change to its fields or page content "
                             "(e.g. a comment)")
            else:
                lines.append(f"- ✏️ Edited: **{row['title']}**{when}: page content changed")
        lines += [f"- ✏️ Renamed: **{a}** → **{b}**{_by(by)}" for a, b, by in d["renamed"]]
        lines += [f"- ➖ Removed: **{row['title']}**" for row in d["removed"]]
        lines.append("")
        for note, label, before, after in contents:
            lines += _content_section(note, label, before, after)
    if ch.removed or any(d["removed"] for d in ch.databases.values()):
        lines += ["_Notion does not say who removed a page or note, so removals are not attributed._", ""]
    return "\n".join(lines)


def _quote(text: str) -> list[str]:
    """Text as a Markdown block quote (kept apart from the log's own headings and lists)."""
    return [f"> {line}".rstrip() for line in (text or "(empty)").splitlines()] or [">"]


def _content_section(note: str, label: str, before: Optional[str], after: str) -> list[str]:
    """The full page content of one note: after, before (for a change) and the lines that changed."""
    lines = [f"### {note}: {label}", ""]
    if before is None:
        return lines + _quote(after) + [""]
    old_lines, new_lines = before.splitlines(), after.splitlines()
    added = [l for l in difflib.ndiff(old_lines, new_lines) if l.startswith("+ ") and l[2:].strip()]
    removed = [l for l in difflib.ndiff(old_lines, new_lines) if l.startswith("- ") and l[2:].strip()]
    if added or removed:
        lines += ["**Lines changed:**", ""]
        lines += [f"- ➕ {l[2:].strip()}" for l in added] + [f"- ➖ {l[2:].strip()}" for l in removed]
        lines.append("")
    lines += ["**Now:**", ""] + _quote(after) + ["", "**Before:**", ""] + _quote(before) + [""]
    return lines


def render_baseline(new: Snapshot) -> str:
    if not new.items and len(new.databases) == 1:  # a single page or database (feed)
        db = next(iter(new.databases.values()))
        lines = [f"# Change log: {new.workspace}", "", f"_First snapshot, taken {_when(new.taken_at)}.{_checked(new)}_", "",
                 f"**{db['title']}** has **{len(db['rows'])}** notes. Future loads and reloads will list what "
                 "changed compared with this snapshot.", "", "## Notes", ""]
        lines += [f"- **{r['title']}**{_by(r.get('by', ''))}" for r in sorted(db["rows"].values(), key=lambda r: r["title"].lower())]
        return "\n".join(lines) + "\n"
    rows = sum(len(d["rows"]) for d in new.databases.values())
    lines = [f"# Change log: {new.workspace}", "",
             f"_First snapshot, taken {_when(new.taken_at)}.{_checked(new)}_", "",
             f"This workspace has **{len(new.items)}** pages and databases"
             + (f", and **{rows}** notes in **{len(new.databases)}** databases" if new.databases else "")
             + ". Future refreshes will list what changed compared with this snapshot.", "",
             "## Contents", ""]
    lines += [f"- {_kind(i['kind']).capitalize()}: **{i['title']}**"
              + (f" ({len(new.databases[iid]['rows'])} notes)" if iid in new.databases else "")
              for iid, i in sorted(new.items.items(), key=lambda kv: kv[1]["title"].lower())]
    return "\n".join(lines) + "\n"


def render_removed_workspace(name: str, when: str, checked_by: str = "") -> str:
    by = f" Checked by {checked_by}." if checked_by else ""
    return (f"# Change log: {name}\n\n_Refreshed {_when(when)}.{by}_\n\n"
            "This workspace is **no longer available** to your account: access was removed, or the workspace "
            "was deleted or renamed out of reach.\n")


# ------------------------------------------------------------------- files
def log_filename(workspace: str, when: datetime) -> str:
    return f"Change log - {safe_filename(workspace)} - {when.strftime(TIMESTAMP)}.md"


def write_log(folder: Path, workspace: str, text: str, when: Optional[datetime] = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    when = when or datetime.now()
    path = folder / log_filename(workspace, when)
    n = 2
    while path.exists():
        path = folder / log_filename(workspace, when).replace(".md", f" ({n}).md")
        n += 1
    path.write_text(text, encoding="utf-8")
    return path


@dataclass
class LogFile:
    path: Path
    workspace: str      # as in the file name, e.g. "Acme Corp (guest)" or "Acme Corp (guest) · Release Notes"
    when: datetime

    @property
    def workspace_name(self) -> str:
        """The workspace only (feed logs also name the page or database)."""
        return self.workspace.split(FEED_SEPARATOR, 1)[0]


def list_logs(folder: Path) -> list[LogFile]:
    """Change logs in ``folder``, newest first."""
    logs = []
    if folder.is_dir():
        for p in folder.glob("Change log - *.md"):
            m = LOG_NAME.match(p.name)
            if m:
                logs.append(LogFile(p, m.group("workspace"), datetime.strptime(m.group("stamp"), TIMESTAMP)))
    return sorted(logs, key=lambda l: (l.when, _copy_number(l.path.name)), reverse=True)


def _copy_number(name: str) -> int:
    """1 for "... 14-32-05.md", n for a same-second "... 14-32-05 (n).md"."""
    m = re.search(r" \((\d+)\)\.md$", name)
    return int(m.group(1)) if m else 1


# ------------------------------------------------------------------ store
class SnapshotStore:
    """Previous snapshots, one JSON file per workspace, plus the list of known workspaces."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)

    def _path(self, workspace_id: str) -> Path:
        return self.folder / f"{re.sub(r'[^0-9A-Za-z_-]', '_', workspace_id)}.json"

    def load(self, workspace_id: str) -> Optional[Snapshot]:
        try:
            return Snapshot.from_json(json.loads(self._path(workspace_id).read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError):
            return None

    def save(self, snap: Snapshot) -> None:
        self._path(snap.workspace_id).write_text(json.dumps(snap.to_json(), ensure_ascii=False), encoding="utf-8")

    def known(self) -> dict[str, str]:
        try:
            return json.loads((self.folder / "_workspaces.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def set_known(self, workspaces: dict[str, str]) -> None:
        (self.folder / "_workspaces.json").write_text(json.dumps(workspaces, ensure_ascii=False), encoding="utf-8")

    def forget(self, workspace_id: str) -> None:
        try:
            self._path(workspace_id).unlink()
        except OSError:
            pass


# --------------------------------------------------------------- recording
def record(source, workspaces: list[TreeNode], store: SnapshotStore, log_dir: Path, include_rows: bool = True,
           always: bool = False, progress: Callable[[int, int, str], None] = lambda *_: None,
           cancelled: Callable[[], bool] = lambda: False, checked_by: str = "",
           include_content: bool = True) -> list[Path]:
    """Snapshot every workspace, compare with the previous refresh and write logs. Returns the logs written.

    ``checked_by`` (the signed-in account) is named in each log, next to the people who made the changes.
    """
    written: list[Path] = []
    now = datetime.now()
    known = store.known()
    current = {w.id: workspace_label(w) for w in workspaces}

    for n, ws in enumerate(workspaces):
        if cancelled():
            return written
        label = workspace_label(ws)
        progress(n, len(workspaces), f"Checking {label} for changes…")
        old = store.load(ws.id)
        try:
            new = take_snapshot(source, ws, include_rows, cancelled, previous=old,
                                include_content=include_content)
            new.checked_by = checked_by
        except Exception:
            continue  # unreachable right now: keep the old snapshot, try again next refresh
        if old is None:
            written.append(write_log(log_dir, label, render_baseline(new), now))
        else:
            ch = compare(old, new)
            if not ch.empty or always:
                written.append(write_log(log_dir, label, render_changes(old, new, ch), now))
        store.save(new)

    for wid, name in known.items():
        if wid not in current and not cancelled():  # access removed (or workspace gone)
            written.append(write_log(log_dir, name, render_removed_workspace(name, now.isoformat(), checked_by), now))
            store.forget(wid)
    store.set_known(current)
    progress(len(workspaces), len(workspaces), "")
    return written


def record_feed(feed, workspace: str, store: SnapshotStore, log_dir: Path, always: bool = False,
                checked_by: str = "", source=None, cancelled: Callable[[], bool] = lambda: False) -> Optional[Path]:
    """Compare a just-loaded page or database with the last time it was loaded; write a log if it changed.

    With ``source``, notes' page content is compared too (downloaded for new and edited notes).
    """
    new = feed_snapshot(feed, workspace)
    new.checked_by = checked_by
    old = store.load(new.workspace_id)
    if source is not None:
        rows = new.databases[feed.id]["rows"]
        before = (old.databases.get(feed.id) or {}).get("rows") if old else None
        fill_contents(source, feed, rows, before, cancelled)
    path = None
    if old is None:
        path = write_log(log_dir, new.workspace, render_baseline(new))
    else:
        ch = compare(old, new)
        if not ch.empty or always:
            path = write_log(log_dir, new.workspace, render_changes(old, new, ch))
    store.save(new)
    return path
