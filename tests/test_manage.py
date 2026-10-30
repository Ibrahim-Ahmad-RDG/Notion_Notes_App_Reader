"""Managing notes (delete, duplicate, set a field on several) and the sidebar's profile picture."""
import pytest

from notion_feed_reader import avatar
from notion_feed_reader.images import ImageError
from notion_feed_reader.models import Block, Entry, RichText
from notion_feed_reader.notes import NoteError, Permission, bulk_value, can_manage, copy_draft, notes_word
from notion_feed_reader.notion.official import OfficialNotionClient
from notion_feed_reader.preferences import Preferences
from tests.test_notes import DB, SPACE, _feed, _internal, _rec

NOTE1 = "11111111-1111-1111-1111-111111111111"
NOTE2 = "33333333-3333-3333-3333-333333333333"


def test_only_database_notes_with_edit_access_can_be_managed():
    feed = _feed()
    assert can_manage(feed, Permission(True)).can_write
    assert "Open a database" in can_manage(None, Permission(True)).reason
    assert "Offline" in can_manage(feed, Permission(True), offline=True).reason
    page = _feed()
    page.kind = "page"
    assert "databases" in can_manage(page, Permission(True)).reason  # a page is never deleted from here
    assert "checking" in can_manage(feed, None).reason
    assert can_manage(feed, Permission(False, "Your access is “can view”.")).reason == "Your access is “can view”."


def test_a_copy_keeps_fields_and_content_and_marks_the_title():
    feed = _feed()
    entry = Entry(id="e1", title="Version 1.0", properties={"Status": "Done", "Tags": "UI, Mobile"},
                  blocks=[Block(type="paragraph", rich_text=[RichText("Body")])])
    draft = copy_draft(feed, entry)
    assert draft.title == "Version 1.0 (copy)" and draft.fields["Status"] == "Done" and "Body" in draft.markdown
    assert entry.title == "Version 1.0"  # the original is untouched


def test_bulk_values_are_checked_like_the_editor_checks_them():
    feed = _feed()
    assert bulk_value(feed, "Status", "Done") == "Done"
    assert bulk_value(feed, "Done", "on") == "Yes"
    with pytest.raises(NoteError, match="not one of"):
        bulk_value(feed, "Status", "Shipped")
    with pytest.raises(NoteError, match="YYYY-MM-DD"):
        bulk_value(feed, "Release date", "tomorrow")
    with pytest.raises(NoteError, match="cannot be changed"):
        bulk_value(feed, "Score", "1")  # a formula
    assert (notes_word(1), notes_word(3)) == ("1 note", "3 notes")


def test_web_api_moves_notes_to_trash_in_one_transaction():
    c, sent = _internal()
    c.store.merge({"block": {
        NOTE1: _rec({"id": NOTE1, "type": "page", "space_id": SPACE, "parent_id": "c1", "parent_table": "collection"}),
        NOTE2: _rec({"id": NOTE2, "type": "page", "space_id": SPACE, "parent_id": "c1", "parent_table": "collection"}),
    }})
    c.get_block = lambda bid: c.store.block(bid)
    assert c.delete_notes(_feed(), [Entry(id=NOTE1, title="a"), Entry(id=NOTE2, title="b")]) == 2
    [(endpoint, payload)] = sent
    ops = payload["transactions"][0]["operations"]
    assert endpoint == "saveTransactionsFanout" and [op["pointer"]["id"] for op in ops] == [NOTE1, NOTE2]
    assert all(op["command"] == "update" and op["args"]["alive"] is False for op in ops)
    assert not any(op["command"] == "listRemove" for op in ops)  # database rows are not in a content list


def test_web_api_sets_one_field_on_several_notes():
    c, sent = _internal()
    assert c.set_field(_feed(), [Entry(id=NOTE1, title="a"), Entry(id=NOTE2, title="b")], "Status", "Done") == 2
    ops = sent[-1][1]["transactions"][0]["operations"]
    props = [op for op in ops if op["command"] == "updateBlockPropertyValue"]
    assert [(op["pointer"]["id"], op["path"]) for op in props] == [(NOTE1, ["properties", "st"]),
                                                                    (NOTE2, ["properties", "st"])]
    assert all(op["args"]["primitiveOp"]["args"] == [["Done"]] for op in props)
    with pytest.raises(NoteError):
        c.set_field(_feed(), [Entry(id=NOTE1, title="a")], "Status", "Shipped")


def test_integration_api_archives_and_patches_each_note():
    c = OfficialNotionClient("secret_x")
    calls = []
    c._request = lambda method, path, *, json=None, params=None, retries=4: calls.append((method, path, json)) or {}
    c.delete_notes(_feed(), [Entry(id=NOTE1, title="a")])
    assert calls == [("PATCH", f"pages/{NOTE1}", {"archived": True})]
    calls.clear()
    c.set_field(_feed(), [Entry(id=NOTE1, title="a"), Entry(id=NOTE2, title="b")], "Tags", "UI, API")
    assert [c[1] for c in calls] == [f"pages/{NOTE1}", f"pages/{NOTE2}"]
    assert calls[0][2] == {"properties": {"Tags": {"multi_select": [{"name": "UI"}, {"name": "API"}]}}}


# ------------------------------------------------------------------ profile picture
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


def test_profile_photo_addresses():
    c, _ = _internal()
    c.store.merge({"notion_user": {"u1": _rec({"id": "u1", "profile_photo": "/images/me.png"})}})
    assert c.profile_photo() == f"{c.host}/images/me.png"
    o = OfficialNotionClient("secret_x")
    o._request = lambda *a, **k: {"name": "Bot", "bot": {"owner": {"type": "user", "user": {
        "avatar_url": "https://example.com/me.png"}}, "workspace_name": "Acme"}}
    o.whoami()
    assert o.profile_photo() == "https://example.com/me.png"
    o._request = lambda *a, **k: {"name": "Bot", "bot": {"owner": {"type": "workspace"}}}
    o.whoami()
    assert o.profile_photo() == ""  # an internal integration belongs to the workspace, not a person


def test_the_picture_follows_the_settings_choice(tmp_path):
    own = tmp_path / "me.png"
    own.write_bytes(PNG)
    data = tmp_path / "data"
    data.mkdir()
    (data / "profile-picture.jpg").write_bytes(b"old")  # the previous choice is replaced
    kept = avatar.keep_picture(str(own), folder=data)
    assert [f.name for f in data.iterdir()] == ["profile-picture.png"]
    assert kept.endswith("profile-picture.png") and open(kept, "rb").read() == PNG
    assert avatar.picture("file", kept, b"notion") == PNG
    assert avatar.picture("notion", kept, b"notion") == b"notion"
    assert avatar.picture("initials", kept, b"notion") is None
    assert avatar.picture("file", str(tmp_path / "gone.png"), b"notion") is None
    with pytest.raises(ImageError):
        avatar.keep_picture(str(tmp_path / "missing.png"), folder=tmp_path)
    assert avatar.initials("Alex Example") == "AE" and avatar.initials("") == ""
    assert Preferences(avatar="nonsense").normalized().avatar == "notion"


def test_notion_photo_is_fetched_through_the_client_and_failures_mean_initials():
    class Source:
        def __init__(self, url, data=None):
            self.url, self.data, self.fetched = url, data, []

        def profile_photo(self):
            return self.url

        def fetch_image(self, url):
            self.fetched.append(url)
            if self.data is None:
                raise ImageError("offline")
            return self.data

    assert avatar.fetch_notion_photo(Source("https://example.com/me.png", PNG)) == PNG
    assert avatar.fetch_notion_photo(Source("https://example.com/me.png")) is None
    none = Source("")
    assert avatar.fetch_notion_photo(none) is None and none.fetched == []
    assert avatar.fetch_notion_photo(object()) is None  # a source without photos
