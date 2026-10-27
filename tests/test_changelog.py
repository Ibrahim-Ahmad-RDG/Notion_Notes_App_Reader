from datetime import datetime, timezone

from notion_feed_reader import changelog
from notion_feed_reader.changelog import SnapshotStore, list_logs, log_filename, record, record_feed
from notion_feed_reader.models import Block, Entry, Feed, RichText, TreeNode

TYPES = {"Version": "text", "Status": "status"}


class Source:
    """A workspace whose content the test changes between refreshes."""

    def __init__(self):
        self.items = [TreeNode(id="db", title="Release Notes", kind="database", has_children=False),
                      TreeNode(id="p1", title="Overview", kind="page", has_children=False)]
        # id -> (title, Version, Status, day edited, last edited by)
        self.rows = {"r1": ("Version 1.0", "1.0", "Done", 1, "Sam Lee"),
                     "r2": ("Version 1.1", "1.1", "In progress", 2, "Sam Lee")}
        self.bodies = {"r1": "Initial release.", "r2": "Sync improvements.\nLogin fixes."}  # page content
        self.body_calls = 0

    def load_body(self, entry):
        self.body_calls += 1
        return [Block(type="paragraph", rich_text=[RichText(line)])
                for line in self.bodies.get(entry.id, "").split("\n") if line]

    def list_children(self, node):
        return list(self.items)

    def load_feed(self, target_id):
        entries = [Entry(id=rid, title=t, properties={"Version": v, "Status": s}, property_types=TYPES,
                         last_edited_time=datetime(2026, 10, day, tzinfo=timezone.utc),
                         created_by="Sam Lee", last_edited_by=by)
                   for rid, (t, v, s, day, by) in self.rows.items()]
        return Feed(id=target_id, title="Release Notes", property_names=list(TYPES), property_types=TYPES,
                    entries=entries, kind="database")


GUEST = TreeNode(id="s1", title="Acme Corp", kind="workspace", is_guest=True)


def test_first_refresh_writes_a_baseline(tmp_path):
    store, logs = SnapshotStore(tmp_path / "snap"), tmp_path / "logs"
    paths = record(Source(), [GUEST], store, logs)
    assert len(paths) == 1 and paths[0].name.startswith("Change log - Acme Corp (guest) - ")
    text = paths[0].read_text(encoding="utf-8")
    assert "First snapshot" in text and "**2** pages and databases" in text and "Release Notes** (2 notes)" in text


def test_changes_between_refreshes(tmp_path):
    store, logs = SnapshotStore(tmp_path / "snap"), tmp_path / "logs"
    src = Source()
    record(src, [GUEST], store, logs)
    # Notion changes: a page renamed, a page added, a note edited, one added, one removed.
    src.items[1] = TreeNode(id="p1", title="Project Overview", kind="page", has_children=False,
                            last_edited_by="Ana Diaz")
    src.items.append(TreeNode(id="p2", title="Known Issues", kind="page", has_children=False,
                              last_edited_by="Ana Diaz"))
    src.rows["r2"] = ("Version 1.1", "1.1", "Done", 5, "Ana Diaz")
    src.rows["r3"] = ("Version 1.2", "1.2", "In progress", 6, "Ana Diaz")
    del src.rows["r1"]
    paths = record(src, [GUEST], store, logs)
    assert len(paths) == 1
    text = paths[0].read_text(encoding="utf-8")
    assert "**Changed by:** Ana Diaz (3), Sam Lee (1)" in text  # Sam Lee created the new note
    assert ("- 1 page or database added\n- 1 page or database renamed\n- 1 note added\n- 1 note removed\n"
            "- 1 note edited") in text
    assert "➕ Added page **Known Issues** by Ana Diaz" in text
    assert "✏️ Renamed page **Overview** → **Project Overview** by Ana Diaz" in text
    assert "## Release Notes" in text
    assert "➕ New: **Version 1.2** by Sam Lee (Version: 1.2; Status: In progress)" in text
    assert "✏️ Edited: **Version 1.1** by Ana Diaz (last edited 2026-10-05" in text
    assert "  - Status: In progress → Done" in text
    assert "➖ Removed: **Version 1.0**\n" in text and "removals are not attributed" in text
    # No change: nothing written; "always" writes a "no changes" log.
    assert record(src, [GUEST], store, logs) == []
    always = record(src, [GUEST], store, logs, always=True)
    assert "No changes since the last refresh." in always[0].read_text(encoding="utf-8")


def test_removed_workspace_and_rows_option(tmp_path):
    store, logs = SnapshotStore(tmp_path / "snap"), tmp_path / "logs"
    record(Source(), [GUEST], store, logs, include_rows=False)
    assert store.load("s1").databases == {}
    paths = record(Source(), [], store, logs)  # access to Acme Corp removed
    assert "no longer available" in paths[0].read_text(encoding="utf-8")
    assert store.load("s1") is None


def test_feed_logs_on_load_and_reload(tmp_path):
    store, logs = SnapshotStore(tmp_path / "snap"), tmp_path / "logs"
    src = Source()
    first = record_feed(src.load_feed("db"), "Acme Corp (guest)", store, logs)
    assert first.name.startswith("Change log - Acme Corp (guest) · Release Notes - ")
    assert "**Release Notes** has **2** notes" in first.read_text(encoding="utf-8")
    assert "- **Version 1.0** by Sam Lee" in first.read_text(encoding="utf-8")
    assert record_feed(src.load_feed("db"), "Acme Corp (guest)", store, logs) is None  # unchanged reload
    src.rows["r1"] = ("Version 1.0", "1.0", "Archived", 9, "Ana Diaz")
    changed = record_feed(src.load_feed("db"), "Acme Corp (guest)", store, logs)
    text = changed.read_text(encoding="utf-8")
    assert "✏️ Edited: **Version 1.0** by Ana Diaz" in text and "  - Status: Done → Archived" in text


def test_file_names_and_listing(tmp_path):
    when = datetime(2026, 10, 8, 14, 32, 5)
    assert log_filename("Acme Corp (guest)", when) == "Change log - Acme Corp (guest) - 2026-10-08 14-32-05.md"
    assert log_filename('A/B: "C"', when) == "Change log - AB C - 2026-10-08 14-32-05.md"
    a = changelog.write_log(tmp_path, "Acme Corp (guest)", "x", when)
    b = changelog.write_log(tmp_path, "Acme Corp (guest)", "y", when)  # same second: kept apart
    c = changelog.write_log(tmp_path, "My Workspace · Meeting Notes", "z", datetime(2026, 10, 9, 8, 0, 0))
    (tmp_path / "notes.txt").write_text("not a log")
    logs = list_logs(tmp_path)
    assert [l.path for l in logs] == [c, b, a]
    assert b.name.endswith("14-32-05 (2).md")
    assert logs[0].workspace_name == "My Workspace" and logs[0].workspace == "My Workspace · Meeting Notes"
    assert list_logs(tmp_path / "missing") == []


def test_unknown_editors_are_left_out(tmp_path):
    """Notion does not always share who edited (e.g. integrations without user access)."""
    store, logs = SnapshotStore(tmp_path / "snap"), tmp_path / "logs"
    src = Source()
    record(src, [GUEST], store, logs)
    src.rows["r1"] = ("Version 1.0", "1.0", "Archived", 9, "")
    text = record(src, [GUEST], store, logs)[0].read_text(encoding="utf-8")
    assert "✏️ Edited: **Version 1.0** (last edited" in text and "Changed by" not in text



def test_snapshots_are_kept_per_account(tmp_path):
    a = changelog.snapshot_store(tmp_path, "Ana@Example.com")
    assert a.folder == changelog.snapshot_store(tmp_path, " ana@example.com").folder
    assert a.folder != changelog.snapshot_store(tmp_path, "sam@example.com").folder
    assert changelog.snapshot_store(tmp_path, "").folder.name == "default"


def test_locked_source_and_feed_wording(tmp_path):
    import threading
    lock = threading.Lock()
    src = changelog.LockedSource(Source(), lock)
    store, logs = SnapshotStore(tmp_path / "snap"), tmp_path / "logs"
    assert record(src, [GUEST], store, logs) and not lock.locked()
    record_feed(src.load_feed("db"), "", store, logs)
    text = record_feed(src.load_feed("db"), "", store, logs, always=True).read_text(encoding="utf-8")
    assert "_Loaded " in text and "compared with the load of" in text and "No changes since the last load." in text



def test_logs_name_who_checked_and_who_changed(tmp_path):
    store, logs = SnapshotStore(tmp_path / "snap"), tmp_path / "logs"
    src = Source()
    first = record(src, [GUEST], store, logs, checked_by="Alex Example <alex@example.com>")
    assert "Checked by Alex Example <alex@example.com>." in first[0].read_text(encoding="utf-8")
    src.rows["r1"] = ("Version 1.0", "1.0", "Archived", 9, "Ana Diaz")
    src.rows["r2"] = ("Version 1.1", "1.1", "Archived", 9, "")  # Notion did not share this editor
    text = record(src, [GUEST], store, logs, checked_by="Alex Example")[0].read_text(encoding="utf-8")
    assert "Checked by Alex Example._" in text and "**Changed by:** Ana Diaz (1)" in text
    assert "Notion did not share who made 1 of these changes." in text
    feed_log = record_feed(src.load_feed("db"), "Acme Corp (guest)", store, logs, checked_by="Alex Example")
    assert "Checked by Alex Example." in feed_log.read_text(encoding="utf-8")
    gone = record(src, [], store, logs, checked_by="Alex Example")[0].read_text(encoding="utf-8")
    assert "no longer available" in gone and "Checked by Alex Example." in gone


def test_old_untitled_page_placeholders_are_not_reported_as_edits(tmp_path):
    """Snapshots from before v1.16.1 have "Untitled page" where a linked page's title now shows."""
    store, logs = SnapshotStore(tmp_path / "snap"), tmp_path / "logs"
    src = Source()
    src.rows = {"r1": ("Version 1.0", "Untitled page", "Done", 1, "Sam Lee")}
    record(src, [GUEST], store, logs)
    src.rows = {"r1": ("Version 1.0", "Login service", "Done", 1, "Sam Lee")}
    assert record(src, [GUEST], store, logs) == []  # the title appearing is not a change
    src.rows = {"r1": ("Version 1.0", "Payments service", "Done", 2, "Ana Diaz")}
    text = record(src, [GUEST], store, logs)[0].read_text(encoding="utf-8")
    assert "Version: Login service → Payments service" in text  # real changes still show



LONG = ("Fixes · Sync retries on timeout when the server is slow to answer · Login page accessibility "
        "for screen readers · Export to Word keeps tables · Hover previews no longer flicker on scroll")


def test_long_values_are_logged_in_full(tmp_path):
    store, logs = SnapshotStore(tmp_path / "snap"), tmp_path / "logs"
    src = Source()
    record(src, [GUEST], store, logs)
    src.rows["r3"] = ("Version 1.2", LONG, "In progress", 6, "Ana Diaz")
    src.rows["r1"] = ("Version 1.0", LONG + " · Hotfix", "Done", 7, "Sam Lee")
    text = record(src, [GUEST], store, logs)[0].read_text(encoding="utf-8")
    assert "…" not in text and len(LONG) > 120
    assert f"- ➕ New: **Version 1.2** by Sam Lee\n  - Version: {LONG}\n  - Status: In progress" in text
    assert (f"  - Version changed:\n    - Before: 1.0\n    - After: {LONG} · Hotfix") in text
    assert "  - Status: In progress → Done" not in text  # r1's status did not change


def test_snapshots_cut_off_by_older_versions_are_not_reported_as_edits(tmp_path):
    store, logs = SnapshotStore(tmp_path / "snap"), tmp_path / "logs"
    src = Source()
    src.rows = {"r1": ("Version 1.0", LONG, "Done", 1, "Sam Lee")}
    record(src, [GUEST], store, logs)
    old = store.load("s1")  # make it look like a pre-v1.16.2 snapshot: value cut to 120 characters
    old.databases["db"]["rows"]["r1"]["fields"]["Version"] = LONG[:119] + "…"
    store.save(old)
    assert record(src, [GUEST], store, logs) == []  # the full text appearing is not a change
    src.rows = {"r1": ("Version 1.0", LONG + " · More", "Done", 2, "Ana Diaz")}
    assert "After: " + LONG + " · More" in record(src, [GUEST], store, logs)[0].read_text(encoding="utf-8")



def test_page_content_is_logged_in_full(tmp_path):
    store, logs = SnapshotStore(tmp_path / "snap"), tmp_path / "logs"
    src = Source()
    record(src, [GUEST], store, logs)
    assert src.body_calls == 2  # the first refresh records every note's page content
    src.bodies["r2"] = "Sync improvements.\nLogin fixes for single sign-on.\nNew export to Word."
    src.rows["r2"] = ("Version 1.1", "1.1", "In progress", 5, "Ana Diaz")  # Notion's last-edited time moves
    src.rows["r3"] = ("Version 1.2", "1.2", "Planned", 6, "Ana Diaz")
    src.bodies["r3"] = "Bulk upload."
    text = record(src, [GUEST], store, logs)[0].read_text(encoding="utf-8")
    assert src.body_calls == 4  # only the edited and the new note were downloaded again
    assert "- ✏️ Edited: **Version 1.1** by Ana Diaz (last edited 2026-10-05" in text
    assert "  - Page content changed: the full text is below" in text
    assert "**: page content changed" not in text  # no longer just a note that something changed
    section = text[text.index("### Version 1.1: page content changed"):]
    assert "**Lines changed:**\n\n- ➕ Login fixes for single sign-on.\n- ➕ New export to Word.\n- ➖ Login fixes." \
        in section
    # Paragraphs are kept apart by an empty quoted line, as in Markdown.
    assert "**Now:**\n\n> Sync improvements.\n>\n> Login fixes for single sign-on.\n>\n> New export to Word." \
        in section
    assert "**Before:**\n\n> Sync improvements.\n>\n> Login fixes." in section
    assert "### Version 1.2: new note\n\n> Bulk upload." in text
    assert "**Changed by:** Ana Diaz (1), Sam Lee (1)" in text  # Sam Lee created Version 1.2


def test_edit_without_visible_change_says_so(tmp_path):
    store, logs = SnapshotStore(tmp_path / "snap"), tmp_path / "logs"
    src = Source()
    record(src, [GUEST], store, logs)
    src.rows["r1"] = ("Version 1.0", "1.0", "Done", 9, "Ana Diaz")  # e.g. a comment was added
    text = record(src, [GUEST], store, logs)[0].read_text(encoding="utf-8")
    assert "**Version 1.0** by Ana Diaz (last edited 2026-10-09 00:00): no change to its fields or page content" \
        in text


def test_snapshots_without_page_content_start_recording_it(tmp_path):
    """Snapshots from before v1.17.0 have no page content: the next refresh records it, without false edits."""
    store, logs = SnapshotStore(tmp_path / "snap"), tmp_path / "logs"
    src = Source()
    record(src, [GUEST], store, logs, include_content=False)
    assert src.body_calls == 0 and "content" not in store.load("s1").databases["db"]["rows"]["r1"]
    assert record(src, [GUEST], store, logs) == []
    assert src.body_calls == 2 and store.load("s1").databases["db"]["rows"]["r1"]["content"] == "Initial release."
    src.bodies["r1"] = "Initial release.\nKnown issue: slow search."
    src.rows["r1"] = ("Version 1.0", "1.0", "Done", 3, "Sam Lee")
    assert "- ➕ Known issue: slow search." in record(src, [GUEST], store, logs)[0].read_text(encoding="utf-8")


def test_feed_loads_compare_page_content_too(tmp_path):
    store, logs = SnapshotStore(tmp_path / "snap"), tmp_path / "logs"
    src = Source()
    record_feed(src.load_feed("db"), "Acme Corp (guest)", store, logs, source=src)
    src.bodies["r1"] = "Initial release, now with notes."
    src.rows["r1"] = ("Version 1.0", "1.0", "Done", 4, "Ana Diaz")
    text = record_feed(src.load_feed("db"), "Acme Corp (guest)", store, logs, source=src).read_text(encoding="utf-8")
    assert "**Now:**\n\n> Initial release, now with notes." in text and "**Before:**\n\n> Initial release." in text
    calls = src.body_calls
    assert record_feed(src.load_feed("db"), "Acme Corp (guest)", store, logs, source=src) is None
    assert src.body_calls == calls  # nothing edited: nothing downloaded
