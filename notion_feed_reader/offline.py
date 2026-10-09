"""Offline library: everything loaded from Notion is kept in a local SQLite database.

While online, the workspace tree, every page or database loaded (with its notes) and every
note's page content that was opened are saved as they arrive. When Notion cannot be
reached, the same calls are answered from the database, so saved feeds can still be
browsed, filtered, previewed and exported.

The database is one file in the app data folder (offline.sqlite3). Rows are kept per
account (a hash of the account name), so switching accounts never mixes content.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from contextlib import nullcontext
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from notion_feed_reader.models import Block, Entry, Feed, RichText, TreeNode
from notion_feed_reader.notion import NetworkError, NotionError
from notion_feed_reader.notion.ids import extract_id

DB_NAME = "offline.sqlite3"
SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS workspaces (
    account TEXT PRIMARY KEY, nodes TEXT NOT NULL, saved_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS children (
    account TEXT NOT NULL, parent_id TEXT NOT NULL, nodes TEXT NOT NULL, saved_at TEXT NOT NULL,
    PRIMARY KEY (account, parent_id));
CREATE TABLE IF NOT EXISTS feeds (
    account TEXT NOT NULL, id TEXT NOT NULL, title TEXT NOT NULL, workspace TEXT NOT NULL,
    kind TEXT NOT NULL, url TEXT NOT NULL, feed TEXT NOT NULL, saved_at TEXT NOT NULL,
    PRIMARY KEY (account, id));
CREATE TABLE IF NOT EXISTS feed_aliases (
    account TEXT NOT NULL, alias TEXT NOT NULL, feed_id TEXT NOT NULL, PRIMARY KEY (account, alias));
CREATE TABLE IF NOT EXISTS entries (
    account TEXT NOT NULL, feed_id TEXT NOT NULL, position INTEGER NOT NULL, id TEXT NOT NULL,
    entry TEXT NOT NULL, PRIMARY KEY (account, feed_id, id));
CREATE TABLE IF NOT EXISTS bodies (
    account TEXT NOT NULL, entry_id TEXT NOT NULL, blocks TEXT NOT NULL, saved_at TEXT NOT NULL,
    PRIMARY KEY (account, entry_id));
"""


class NotSavedOffline(NotionError):
    """Offline, and this item was never loaded while online."""


def account_key(account: str) -> str:
    text = account.strip().lower()
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16] if text else "default"


def _key(notion_id: str) -> str:
    """Ids arrive with or without dashes (links vs API): compare them in one form."""
    return notion_id.replace("-", "").lower()


def _link_id(url: str) -> str:
    try:
        return extract_id(url) if url else ""
    except Exception:  # not a Notion link
        return ""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ------------------------------------------------------------ serialization
def _dt(value: Optional[str]) -> Optional[datetime]:
    return datetime.fromisoformat(value) if value else None


def _rich(items: list) -> list[RichText]:
    return [RichText(**r) for r in items or []]


def block_to_json(b: Block) -> dict:
    return asdict(b)


def block_from_json(d: dict) -> Block:
    known = {f.name for f in fields(Block)}
    d = {k: v for k, v in d.items() if k in known}
    return Block(**{**d,
                    "rich_text": _rich(d.get("rich_text")),
                    "caption": _rich(d.get("caption")),
                    "children": [block_from_json(c) for c in d.get("children") or []],
                    "rows": [[_rich(cell) for cell in row] for row in d.get("rows") or []]})


def entry_to_json(e: Entry) -> dict:
    d = asdict(e)
    d["created_time"] = e.created_time.isoformat() if e.created_time else None
    d["last_edited_time"] = e.last_edited_time.isoformat() if e.last_edited_time else None
    d.pop("blocks", None)  # page content is stored separately (bodies table)
    return d


def entry_from_json(d: dict, blocks: Optional[list[Block]] = None) -> Entry:
    known = {f.name for f in fields(Entry)}
    d = {k: v for k, v in d.items() if k in known}
    return Entry(**{**d,
                    "rich_properties": {k: _rich(v) for k, v in (d.get("rich_properties") or {}).items()},
                    "created_time": _dt(d.get("created_time")),
                    "last_edited_time": _dt(d.get("last_edited_time")),
                    "blocks": blocks})


def node_to_json(n: TreeNode) -> dict:
    return asdict(n)


def node_from_json(d: dict) -> TreeNode:
    known = {f.name for f in fields(TreeNode)}
    return TreeNode(**{k: v for k, v in d.items() if k in known})


# ------------------------------------------------------------------ store
@dataclass
class SavedFeed:
    id: str
    title: str
    workspace: str
    kind: str
    url: str
    saved_at: str
    notes: int
    contents: int  # notes whose page content is saved too


class OfflineStore:
    """The SQLite database. Safe to use from worker threads (one connection, one lock)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(SCHEMA)
        self._db.execute("INSERT OR IGNORE INTO meta VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
        self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _write(self, sql: str, *rows) -> None:
        with self._lock, self._db:
            self._db.executemany(sql, rows) if len(rows) != 1 else self._db.execute(sql, rows[0])

    def _one(self, sql: str, args: tuple):
        with self._lock:
            return self._db.execute(sql, args).fetchone()

    def _all(self, sql: str, args: tuple) -> list:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    # ------------------------------------------------------------- meta
    def get_meta(self, key: str, default: str = "") -> str:
        row = self._one("SELECT value FROM meta WHERE key = ?", (key,))
        return row[0] if row else default

    def set_meta(self, key: str, value: str) -> None:
        self._write("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, value))

    # -------------------------------------------------------- workspaces
    def save_workspaces(self, account: str, nodes: list[TreeNode]) -> None:
        self._write("INSERT OR REPLACE INTO workspaces VALUES (?, ?, ?)",
                    (account_key(account), json.dumps([node_to_json(n) for n in nodes]), _now()))

    def workspaces(self, account: str) -> Optional[list[TreeNode]]:
        row = self._one("SELECT nodes FROM workspaces WHERE account = ?", (account_key(account),))
        return [node_from_json(d) for d in json.loads(row[0])] if row else None

    def save_children(self, account: str, parent_id: str, nodes: list[TreeNode]) -> None:
        self._write("INSERT OR REPLACE INTO children VALUES (?, ?, ?, ?)",
                    (account_key(account), _key(parent_id), json.dumps([node_to_json(n) for n in nodes]), _now()))

    def children(self, account: str, parent_id: str) -> Optional[list[TreeNode]]:
        row = self._one("SELECT nodes FROM children WHERE account = ? AND parent_id = ?",
                        (account_key(account), _key(parent_id)))
        return [node_from_json(d) for d in json.loads(row[0])] if row else None

    # ------------------------------------------------------------- feeds
    def save_feed(self, account: str, feed: Feed, requested_id: str = "") -> None:
        acc, fid, now = account_key(account), _key(feed.id), _now()
        meta = asdict(feed)
        meta.pop("entries")
        with self._lock, self._db:
            self._db.execute("INSERT OR REPLACE INTO feeds VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                             (acc, fid, feed.title, feed.workspace, feed.kind, feed.url, json.dumps(meta), now))
            self._db.execute("DELETE FROM entries WHERE account = ? AND feed_id = ?", (acc, fid))
            self._db.executemany("INSERT OR REPLACE INTO entries VALUES (?, ?, ?, ?, ?)",
                                 [(acc, fid, n, _key(e.id), json.dumps(entry_to_json(e)))
                                  for n, e in enumerate(feed.entries)])
            # Also findable by the id in its link (Recent list, reopening the last feed, pasted links).
            for alias in {fid, _key(requested_id), _key(_link_id(feed.url))} - {""}:
                self._db.execute("INSERT OR REPLACE INTO feed_aliases VALUES (?, ?, ?)", (acc, alias, fid))

    def feed(self, account: str, notion_id: str) -> Optional[Feed]:
        """The saved copy of a page or database (by its own id or the id it was opened with)."""
        acc = account_key(account)
        alias = self._one("SELECT feed_id FROM feed_aliases WHERE account = ? AND alias = ?",
                          (acc, _key(notion_id)))
        fid = alias[0] if alias else _key(notion_id)
        row = self._one("SELECT feed, saved_at FROM feeds WHERE account = ? AND id = ?", (acc, fid))
        if not row:
            return None
        meta = json.loads(row[0])
        known = {f.name for f in fields(Feed)}
        feed = Feed(**{k: v for k, v in meta.items() if k in known and k != "entries"})
        feed.saved_at = row[1]
        bodies = dict(self._all(
            "SELECT b.entry_id, b.blocks FROM bodies b JOIN entries e ON e.account = b.account AND e.id = b.entry_id "
            "WHERE e.account = ? AND e.feed_id = ?", (acc, fid)))
        for (eid, data) in self._all("SELECT id, entry FROM entries WHERE account = ? AND feed_id = ? "
                                     "ORDER BY position", (acc, fid)):
            blocks = [block_from_json(b) for b in json.loads(bodies[eid])] if eid in bodies else None
            feed.entries.append(entry_from_json(json.loads(data), blocks))
        return feed

    def save_body(self, account: str, entry_id: str, blocks: list[Block]) -> None:
        self._write("INSERT OR REPLACE INTO bodies VALUES (?, ?, ?, ?)",
                    (account_key(account), _key(entry_id), json.dumps([block_to_json(b) for b in blocks]), _now()))

    def body(self, account: str, entry_id: str) -> Optional[list[Block]]:
        row = self._one("SELECT blocks FROM bodies WHERE account = ? AND entry_id = ?",
                        (account_key(account), _key(entry_id)))
        return [block_from_json(b) for b in json.loads(row[0])] if row else None

    # ----------------------------------------------------------- library
    def saved_feeds(self, account: str) -> list[SavedFeed]:
        """Every saved page or database, most recently saved first."""
        acc = account_key(account)
        rows = self._all(
            "SELECT f.id, f.title, f.workspace, f.kind, f.url, f.saved_at, "
            "  (SELECT COUNT(*) FROM entries e WHERE e.account = f.account AND e.feed_id = f.id), "
            "  (SELECT COUNT(*) FROM entries e JOIN bodies b ON b.account = e.account AND b.entry_id = e.id "
            "   WHERE e.account = f.account AND e.feed_id = f.id) "
            "FROM feeds f WHERE f.account = ? ORDER BY f.saved_at DESC, f.title", (acc,))
        return [SavedFeed(*r) for r in rows]

    def delete_feed(self, account: str, feed_id: str) -> None:
        acc, fid = account_key(account), _key(feed_id)
        with self._lock, self._db:
            self._db.execute("DELETE FROM bodies WHERE account = ? AND entry_id IN "
                             "(SELECT id FROM entries WHERE account = ? AND feed_id = ?)", (acc, acc, fid))
            for table, column in (("entries", "feed_id"), ("feeds", "id"), ("feed_aliases", "feed_id")):
                self._db.execute(f"DELETE FROM {table} WHERE account = ? AND {column} = ?", (acc, fid))

    def clear(self) -> None:
        """Remove every saved copy, for every account."""
        with self._lock, self._db:
            for table in ("workspaces", "children", "feeds", "feed_aliases", "entries", "bodies"):
                self._db.execute(f"DELETE FROM {table}")
        with self._lock:
            self._db.execute("VACUUM")

    def size_bytes(self) -> int:
        return sum(p.stat().st_size for p in self.path.parent.glob(self.path.name + "*") if p.is_file())


def open_store(app_data: Path) -> OfflineStore:
    return OfflineStore(app_data / DB_NAME)


# ---------------------------------------------------------- caching source
class CachedSource:
    """Wraps a Notion client: saves what it loads, and answers from the saved copies when offline.

    ``offline`` turns on after a network error (or from the start, when signing in without a
    connection) and stays on until ``go_online()`` (Refresh workspaces), so an offline session
    is not slowed down by a failing request on every click.
    """

    def __init__(self, source, store: OfflineStore, account: str, *, save: bool = True,
                 offline: bool = False) -> None:
        self.source, self.store, self.account = source, store, account
        self.save = save
        self.offline = offline
        if account and save:
            store.set_meta("last_account", account)

    def __getattr__(self, name: str):  # anything else (whoami, ...) goes to the client
        # Read the client from __dict__: during start-up or shutdown "source" may not exist, and
        # looking it up normally would call __getattr__ again, forever.
        source = self.__dict__.get("source")
        if source is None or name.startswith("__"):
            raise AttributeError(name)
        return getattr(source, name)

    def go_online(self) -> None:
        self.offline = False

    def _call(self, online: Callable, saved: Callable, keep: Callable, what: str):
        if not self.offline:
            try:
                result = online()
            except NetworkError:
                self.offline = True
            else:
                if self.save:
                    keep(result)
                return result
        result = saved()
        if result is None:
            raise NotSavedOffline(f"You are offline, and {what} was not saved for offline use. "
                                  "It is saved the next time you open it while online.")
        return result

    def list_workspaces(self) -> list[TreeNode]:
        return self._call(self.source.list_workspaces, lambda: self.store.workspaces(self.account),
                          lambda nodes: self.store.save_workspaces(self.account, nodes), "the workspace list")

    def list_children(self, node: TreeNode) -> list[TreeNode]:
        return self._call(lambda: self.source.list_children(node),
                          lambda: self.store.children(self.account, node.id),
                          lambda nodes: self.store.save_children(self.account, node.id, nodes),
                          f"the contents of “{node.title}”")

    def load_feed(self, target_id: str) -> Feed:
        return self._call(lambda: self.source.load_feed(target_id),
                          lambda: self.store.feed(self.account, target_id),
                          lambda feed: self.store.save_feed(self.account, feed, target_id),
                          "this page or database")

    def load_body(self, entry: Entry) -> list[Block]:
        if self.offline:
            saved = self.store.body(self.account, entry.id)
            return saved if saved is not None else [Block(type="paragraph", rich_text=[RichText(
                "This note's page content was not saved for offline use. Open it while online, or use "
                "“Save for offline” on its page or database.", italic=True)])]
        return self._call(lambda: self.source.load_body(entry), lambda: self.store.body(self.account, entry.id),
                          lambda blocks: self.store.save_body(self.account, entry.id, blocks),
                          f"“{entry.title}”")

    def save_for_offline(self, feed: Feed, progress: Callable[[int, int, str], None] = lambda *_: None,
                         cancelled: Callable[[], bool] = lambda: False, lock=None) -> int:
        """Download and save the page content of every note in ``feed``. Returns how many were saved.

        ``lock`` (the GUI's Notion lock) is held per note, so the app stays usable meanwhile.
        """
        saved = 0
        for n, entry in enumerate(feed.entries):
            if cancelled() or self.offline:
                break
            progress(n, len(feed.entries), entry.title)
            try:
                with lock or nullcontext():
                    blocks = self.source.load_body(entry)
            except NetworkError:
                self.offline = True
                break
            self.store.save_body(self.account, entry.id, blocks)
            entry.blocks = blocks
            saved += 1
        progress(len(feed.entries), len(feed.entries), "")
        return saved
