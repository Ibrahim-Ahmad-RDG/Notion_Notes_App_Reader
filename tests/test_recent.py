from notion_feed_reader import recent
from notion_feed_reader.recent import RecentList, relative_time


def test_touch_orders_by_last_opened_and_keeps_details():
    r = RecentList()
    r.touch("u1", "DW Release Notes", "Altodata", "database", when=100)
    r.touch("u2", "Other notes", "Altodata", when=200)
    assert [i.url for i in r] == ["u2", "u1"]
    r.touch("u1", when=300)  # reopened: moves to the top, keeps title/workspace
    first = r.items[0]
    assert (first.url, first.title, first.workspace, first.kind) == ("u1", "DW Release Notes", "Altodata", "database")


def test_pins_stay_on_top_and_are_never_dropped(monkeypatch):
    monkeypatch.setattr(recent, "MAX_UNPINNED", 3)
    r = RecentList()
    r.touch("pinned", when=1)
    r.toggle_pin("pinned")
    for n in range(10):
        r.touch(f"u{n}", when=10 + n)
    assert [i.url for i in r] == ["pinned", "u9", "u8", "u7"]
    r.toggle_pin("pinned")
    assert "pinned" in [i.url for i in r]  # unpinning does not drop it until the list is trimmed again


def test_configurable_limit():
    r = RecentList(limit=5)
    for n in range(8):
        r.touch(f"u{n}", when=n)
    assert len(r) == 5
    r.toggle_pin("u3")
    r.set_limit(2)
    assert [i.url for i in r] == ["u3", "u7", "u6"]  # pinned + 2 most recent


def test_remove_and_clear_unpinned():
    r = RecentList()
    for n in range(3):
        r.touch(f"u{n}", when=n)
    r.toggle_pin("u0")
    r.remove("u2")
    assert [i.url for i in r] == ["u0", "u1"]
    r.clear_unpinned()
    assert [i.url for i in r] == ["u0"]


def test_json_round_trip_and_old_format():
    r = RecentList()
    r.touch("u1", "A", "Altodata", "page", when=5)
    r.toggle_pin("u1")
    again = RecentList.from_json(r.to_json())
    assert again.items[0] == r.items[0]
    old = RecentList.from_json([{"title": "First", "url": "a"}, {"title": "Second", "url": "b"},
                                {"url": ""}, "junk", {"title": "dup", "url": "a"}])
    assert [(i.url, i.title) for i in old] == [("a", "First"), ("b", "Second")]
    assert relative_time(old.items[0].opened_at) == ""  # time unknown for migrated items
    assert old.groups()[0].icon == "📁"
    assert RecentList.from_json(None).items == []


def test_groups_like_the_workspace_tree():
    r = RecentList()
    r.touch("a", "Release notes", "Altodata", workspace_id="s1", is_guest=True, when=10)
    r.touch("b", "Personal page", "My workspace", workspace_id="s2", when=20)
    r.touch("c", "Sprint notes", "Altodata", workspace_id="s1", when=30)
    r.touch("d", "Pasted link", when=5)
    r.toggle_pin("a")
    groups = r.groups()
    assert [(g.name, g.is_guest) for g in groups] == [("Altodata", True), ("My workspace", False),
                                                    ("Other pages", False)]
    assert [i.url for i in groups[0].items] == ["a", "c"]  # pinned first within the workspace


def test_relative_time():
    now = 1_000_000.0
    assert relative_time(now - 5, now) == "just now"
    assert relative_time(now - 600, now) == "10 min ago"
    assert relative_time(now - 7200, now) == "2 h ago"
    assert relative_time(now - 90000, now) == "yesterday"
    assert relative_time(now - 3 * 86400, now) == "3 days ago"


def test_short_time_fits_the_sidebar():
    import time
    from notion_feed_reader.recent import short_time
    now = time.mktime((2026, 11, 30, 12, 0, 0, 0, 0, -1))
    assert short_time(0, now) == ""
    assert short_time(now - 5, now) == "just now"
    assert short_time(now - 600, now) == "10m ago"
    assert short_time(now - 7200, now) == "2h ago"
    assert short_time(now - 90000, now) == "yesterday"
    assert short_time(now - 3 * 86400, now) == "3d ago"
    assert short_time(now - 20 * 86400, now) == "10 Nov"
    assert short_time(time.mktime((2025, 3, 4, 12, 0, 0, 0, 0, -1)), now) == "4 Mar 25"
    assert max(len(short_time(now - s, now)) for s in (5, 600, 7200, 90000, 3 * 86400, 20 * 86400)) <= 9

