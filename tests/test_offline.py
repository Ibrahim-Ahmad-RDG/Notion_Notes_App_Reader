"""Offline library: what was loaded online is answered from SQLite when Notion cannot be reached."""
import sqlite3

import pytest

from notion_feed_reader.notion import NetworkError
from notion_feed_reader.offline import CachedSource, NotSavedOffline, OfflineStore, open_store
from tests.fakes import FakeSource


class Switchable(FakeSource):
    """The fake Notion source, with a network that can be unplugged."""

    def __init__(self):
        super().__init__()
        self.online = True
        self.calls = 0

    def _net(self):
        self.calls += 1
        if not self.online:
            raise NetworkError("Network error: no connection")

    def whoami(self):
        self._net()
        return super().whoami()

    def list_workspaces(self):
        self._net()
        return super().list_workspaces()

    def list_children(self, node):
        self._net()
        return super().list_children(node)

    def load_feed(self, target_id):
        self._net()
        return super().load_feed(target_id)

    def load_body(self, entry):
        self._net()
        return super().load_body(entry)


@pytest.fixture
def store(tmp_path):
    s = open_store(tmp_path)
    yield s
    s.close()


def test_everything_loaded_online_is_there_offline(store):
    src = Switchable()
    cached = CachedSource(src, store, "Alex Example")
    workspaces = cached.list_workspaces()
    guest = next(w for w in workspaces if w.is_guest)
    children = cached.list_children(guest)
    feed = cached.load_feed("db")
    body = cached.load_body(feed.entries[0])
    assert feed.saved_at == ""  # a live copy

    src.online = False
    assert [w.title for w in cached.list_workspaces()] == [w.title for w in workspaces]
    assert cached.offline
    assert [(c.title, c.kind) for c in cached.list_children(guest)] == [(c.title, c.kind) for c in children]
    saved = cached.load_feed("db")
    assert saved.saved_at and saved.title == feed.title and saved.workspace == feed.workspace
    assert [e.title for e in saved.entries] == [e.title for e in feed.entries]
    first = saved.entries[0]
    assert first.properties == feed.entries[0].properties
    assert first.rich_properties == feed.entries[0].rich_properties  # Description keeps its formatting
    assert first.last_edited_time == feed.entries[0].last_edited_time
    assert first.blocks == body  # page content opened online is saved too
    assert saved.entries[1].blocks is None
    note = cached.load_body(saved.entries[1])  # not opened online: a note instead of an error
    assert "not saved for offline use" in note[0].rich_text[0].text


def test_offline_stays_offline_until_refresh(store):
    src = Switchable()
    cached = CachedSource(src, store, "Alex Example")
    cached.load_feed("db")
    src.online = False
    cached.load_feed("db")
    calls = src.calls
    cached.load_feed("db")
    assert src.calls == calls  # no slow failing request on every click
    src.online = True
    cached.go_online()
    assert cached.load_feed("db").saved_at == ""


def test_never_saved_is_a_clear_error(store):
    src = Switchable()
    src.online = False
    cached = CachedSource(src, store, "Alex Example")
    with pytest.raises(NotSavedOffline, match="not saved for offline use"):
        cached.load_feed("db")


def test_opened_by_link_or_by_id(store):
    src = Switchable()
    cached = CachedSource(src, store, "Alex Example")
    feed = cached.load_feed("0123456789abcdef0123456789abcdef")  # e.g. a pasted link's id
    src.online = False
    assert cached.load_feed("0123456789abcdef0123456789abcdef").title == feed.title
    assert cached.load_feed(feed.id).title == feed.title
    from notion_feed_reader.notion.ids import extract_id
    assert cached.load_feed(extract_id(feed.url)).title == feed.title  # as the Recent list opens it


def test_accounts_are_kept_apart(store):
    src = Switchable()
    CachedSource(src, store, "Alex Example").load_feed("db")
    src.online = False
    with pytest.raises(NotSavedOffline):
        CachedSource(src, store, "Sam Lee", offline=True).load_feed("db")
    assert store.get_meta("last_account") == "Sam Lee"


def test_save_for_offline_library_and_delete(store):
    src = Switchable()
    cached = CachedSource(src, store, "Alex Example")
    feed = cached.load_feed("db")
    assert cached.save_for_offline(feed) == len(feed.entries)
    [saved] = store.saved_feeds("Alex Example")
    assert (saved.title, saved.notes, saved.contents) == (feed.title, 3, 3)
    src.online = False
    assert all(e.blocks for e in cached.load_feed("db").entries)
    store.delete_feed("Alex Example", feed.id)
    assert store.saved_feeds("Alex Example") == []
    with pytest.raises(NotSavedOffline):
        cached.load_feed("db")


def test_switched_off_saves_nothing(store):
    src = Switchable()
    CachedSource(src, store, "Alex Example", save=False).load_feed("db")
    assert store.saved_feeds("Alex Example") == []


def test_it_is_a_real_sqlite_database(tmp_path):
    store = OfflineStore(tmp_path / "offline.sqlite3")
    CachedSource(Switchable(), store, "Alex Example").load_feed("db")
    assert store.size_bytes() > 0
    store.close()
    with sqlite3.connect(str(tmp_path / "offline.sqlite3")) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert {"feeds", "entries", "bodies", "workspaces", "children"} <= tables
        assert db.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == 3
    again = OfflineStore(tmp_path / "offline.sqlite3")  # reopened later: still there
    assert again.saved_feeds("Alex Example")[0].notes == 3
    again.clear()
    assert again.saved_feeds("Alex Example") == []
    again.close()
