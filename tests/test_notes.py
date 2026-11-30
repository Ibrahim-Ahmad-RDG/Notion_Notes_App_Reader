"""Creating and editing notes: Markdown inserts, validation, permissions and what is sent to Notion."""
import pytest

from notion_feed_reader.models import Block, Entry, Feed, RichText
from notion_feed_reader.notes import (NoteDraft, NoteError, choices_for, draft_from_entry, editable_fields,
                                      insert_markdown, unsupported_blocks, validate)
from notion_feed_reader.notion.internal import InternalNotionClient
from notion_feed_reader.notion.official import OfficialNotionClient

SPACE = "22222222-2222-2222-2222-222222222222"
DB = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
TYPES = {"Version": "text", "Status": "status", "Tags": "multi_select", "Release date": "date",
         "Done": "checkbox", "Owner": "person", "Score": "formula"}


def _feed(**extra):
    return Feed(id=DB, title="Release Notes", kind="database", property_names=list(TYPES), property_types=TYPES,
                property_options={"Status": ["Planned", "In progress", "Done"], "Tags": ["UI", "API"]},
                entries=[Entry(id="e1", title="Version 1.0", properties={"Status": "Done", "Tags": "UI, Mobile"})],
                **extra)


# ------------------------------------------------------------------ Markdown inserts
def test_inline_styles_wrap_the_selection_or_a_placeholder():
    assert insert_markdown("bold", "make this bold", 10, 14) == ("make this **bold**", 12, 16)
    text, s, e = insert_markdown("italic", "abc", 3, 3)
    assert text == "abc*italic text*" and text[s:e] == "italic text"
    text, s, e = insert_markdown("link", "see docs", 4, 8)
    assert text == "see [docs](https://)" and text[s:e] == "https://"


def test_line_styles_apply_to_every_selected_line_and_replace_old_markers():
    text = "first\nsecond\nthird"
    assert insert_markdown("bullet", text, 0, 12)[0] == "- first\n- second\nthird"
    assert insert_markdown("number", text, 0, len(text))[0] == "1. first\n2. second\n3. third"
    assert insert_markdown("h2", "# Title", 2, 2)[0] == "## Title"  # a heading becomes another level
    assert insert_markdown("todo", "- item", 3, 3)[0] == "- [ ] item"


def test_blocks_go_on_their_own_lines():
    text, s, e = insert_markdown("codeblock", "Intro", 5, 5)
    assert text == "Intro\n\n```\ncode\n```\n" and text[s:e] == "code"
    assert insert_markdown("divider", "", 0, 0)[0] == "---\n"
    assert "| Column 1 | Column 2 |" in insert_markdown("table", "x", 1, 1)[0]
    assert insert_markdown("image", "", 0, 0, url="https://example.com/a.png")[0] == \
        "![image](https://example.com/a.png)\n"


# ------------------------------------------------------------------ fields and validation
def test_only_writable_fields_are_offered_with_their_options():
    feed = _feed()
    assert editable_fields(feed) == ["Version", "Status", "Tags", "Release date", "Done"]  # not person/formula
    assert choices_for(feed, "Tags") == ["UI", "API", "Mobile"]  # options plus values in use


def test_validation_explains_what_to_fix():
    feed = _feed()
    with pytest.raises(NoteError, match="title"):
        validate(feed, NoteDraft("  "))
    with pytest.raises(NoteError, match="YYYY-MM-DD"):
        validate(feed, NoteDraft("x", {"Release date": "28/10/2026"}))
    with pytest.raises(NoteError, match="not one of this database's options"):
        validate(feed, NoteDraft("x", {"Status": "Shipped"}))
    ok = validate(feed, NoteDraft(" Version 2.0 ", {"Done": "true", "Tags": "UI,API", "Owner": "Sam"}, "Body"))
    assert ok.title == "Version 2.0" and ok.fields == {"Done": "Yes", "Tags": "UI, API"}  # Owner is read-only
    assert ok.markdown == "Body\n"


def test_notes_with_content_the_editor_cannot_keep_edit_fields_only():
    feed = _feed()
    entry = Entry(id="e1", title="Version 1.0", properties={"Version": "1.0"},
                  blocks=[Block(type="paragraph", rich_text=[RichText("Hi")]), Block(type="child_database")])
    assert unsupported_blocks(entry.blocks) == ["child_database"]
    draft = draft_from_entry(feed, entry)
    assert not draft.content_editable and draft.fields["Version"] == "1.0"
    entry.blocks = [Block(type="heading_2", rich_text=[RichText("Fixes")]),
                    Block(type="bulleted_list_item", rich_text=[RichText("Sync", bold=True)])]
    draft = draft_from_entry(feed, entry)
    assert draft.content_editable and draft.markdown == "## Fixes\n\n- **Sync**\n"


# ------------------------------------------------------------------ web API (internal client)
def _rec(value, role="editor"):
    return {"spaceId": SPACE, "value": {"value": value, "role": role}}


def _internal(role="editor"):
    c = InternalNotionClient("tok", "u1")
    sent = []

    def post(endpoint, payload, retries=4, headers=None):
        sent.append((endpoint, payload))
        assert headers == {"x-notion-space-id": SPACE}
        return {}
    c._post = post
    c.store.merge({
        "block": {DB: _rec({"id": DB, "type": "collection_view_page", "space_id": SPACE, "collection_id": "c1"},
                           role)},
        "collection": {"c1": _rec({"id": "c1", "space_id": SPACE, "schema": {
            "title": {"name": "Name", "type": "title"}, "v1": {"name": "Version", "type": "text"},
            "st": {"name": "Status", "type": "status"}, "tg": {"name": "Tags", "type": "multi_select"},
            "rd": {"name": "Release date", "type": "date"}, "dn": {"name": "Done", "type": "checkbox"}}})},
    })
    return c, sent


def test_guest_access_decides_whether_notes_can_be_written():
    assert _internal("editor")[0].permission(_feed()).can_write
    assert _internal("read_and_write")[0].permission(_feed()).can_write
    viewer = _internal("reader")[0].permission(_feed())
    assert not viewer.can_write and "can view" in viewer.reason and "Can edit" in viewer.reason
    assert "can comment" in _internal("comment_only")[0].permission(_feed()).reason


def test_new_note_in_a_database_is_one_transaction():
    c, sent = _internal()
    md = "## Fixes\n\n- **Sync** retries\n- [x] Tested\n\n```python\nprint(1)\n```\n\n| A | B |\n| --- | --- |\n| 1 | 2 |"
    page_id = c.create_note(_feed(), NoteDraft("Version 2.0", {"Version": "2.0 *beta*", "Status": "Done",
                                                               "Tags": "UI, API", "Release date": "2026-10-28",
                                                               "Done": "yes"}, md))
    [(endpoint, payload)] = sent
    assert endpoint == "saveTransactionsFanout"  # what Notion's web app uses now
    ops = payload["transactions"][0]["operations"]
    assert payload["transactions"][0]["spaceId"] == SPACE
    page = ops[0]["args"]
    assert ops[0]["command"] == "set" and page["id"] == page_id and page["type"] == "page"
    assert (page["parent_id"], page["parent_table"]) == ("c1", "collection") and page["created_by_id"] == "u1"
    assert page["space_id"] == SPACE and page["version"] == 1
    assert page["properties"] == {"title": [["Version 2.0"]]}  # a plain set is accepted for the title only

    def prop_ops(block_id):
        """Other properties go through Notion's "high-level" updateBlockPropertyValue operation."""
        out = {}
        for op in ops:
            if op["pointer"]["id"] == block_id and op["command"] == "updateBlockPropertyValue":
                assert op["path"][0] == "properties" and op["args"]["primitiveOp"]["command"] == "set"
                out[op["path"][1]] = op["args"]["primitiveOp"]["args"]
        return out
    props = prop_ops(page_id)
    assert props["v1"] == [["2.0 "], ["beta", [["i"]]]]  # Markdown in a text field becomes formatting
    assert props["st"] == [["Done"]] and props["tg"] == [["UI,API"]] and props["dn"] == [["Yes"]]
    assert props["rd"] == [["‣", [["d", {"type": "date", "start_date": "2026-10-28"}]]]]
    assert not any(op["command"] == "set" and op["path"][:1] == ["properties"] and op["path"] != ["properties", "title"]
                   for op in ops)
    blocks = [op["args"] for op in ops if op["command"] == "set" and op["args"].get("parent_id") == page_id]
    assert [b["type"] for b in blocks] == ["sub_header", "bulleted_list", "to_do", "code", "table"]
    assert blocks[1]["properties"]["title"] == [["Sync", [["b"]]], [" retries"]]
    assert prop_ops(blocks[2]["id"]) == {"checked": [["Yes"]]}
    assert prop_ops(blocks[3]["id"]) == {"language": [["python"]]}
    rows = [op["args"] for op in ops if op["command"] == "set" and op["args"].get("type") == "table_row"]
    assert [list(prop_ops(r["id"]).values()) for r in rows] == [[[["A"]], [["B"]]], [[["1"]], [["2"]]]]
    order = [op["args"] for op in ops if op["command"] == "listAfter" and op["pointer"]["id"] == page_id]
    assert [o.get("after") for o in order][1:] == [b["id"] for b in blocks][:-1]  # kept in order


def test_editing_a_note_replaces_its_page_content_only_when_it_can():
    c, sent = _internal()
    note = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"
    c.store.merge({"block": {note: _rec({"id": note, "type": "page", "space_id": SPACE, "content": ["old1"]})}})
    entry = Entry(id=note, title="Old", blocks=[Block(type="paragraph", rich_text=[RichText("old")])])
    c.update_note(_feed(), entry, NoteDraft("New title", {"Status": "In progress"}, "New text"))
    ops = sent[-1][1]["transactions"][0]["operations"]
    assert {"pointer": {"table": "block", "id": "old1", "spaceId": SPACE}, "path": [], "command": "update",
            "args": {"alive": False}} in ops
    assert {"pointer": {"table": "block", "id": note, "spaceId": SPACE}, "path": ["properties", "st"],
            "command": "updateBlockPropertyValue",
            "args": {"primitiveOp": {"command": "set", "args": [["In progress"]]}}} in ops
    assert any(op["command"] == "set" and isinstance(op["args"], dict)
               and op["args"].get("properties", {}).get("title") == [["New text"]] for op in ops)
    entry.blocks.append(Block(type="child_database"))
    with pytest.raises(NoteError, match="only its title and fields"):
        c.update_note(_feed(), entry, NoteDraft("x", {}, "y"))
    sent.clear()
    c.update_note(_feed(), entry, NoteDraft("Renamed", {}, "", content_editable=False))
    assert not any(op["command"] == "listRemove" for op in sent[-1][1]["transactions"][0]["operations"])


# ------------------------------------------------------------------ official API
def test_official_api_new_note_request():
    c = OfficialNotionClient("secret_x")
    calls = []

    def request(method, path, *, json=None, params=None, retries=4):
        calls.append((method, path, json))
        if path.startswith("databases/"):
            return {"properties": {"Name": {"type": "title"}}}
        return {"id": "new-page"}
    c._request = request
    long = "x" * 2500
    assert c.create_note(_feed(), NoteDraft("Version 2.0", {"Status": "Done", "Tags": "UI", "Done": "No"},
                                            "Hello\n\n" + long)) == "new-page"
    method, path, body = calls[-1]
    assert (method, path) == ("POST", "pages") and body["parent"] == {"database_id": DB}
    props = body["properties"]
    assert props["Name"]["title"][0]["text"]["content"] == "Version 2.0"
    assert props["Status"] == {"status": {"name": "Done"}} and props["Tags"] == {"multi_select": [{"name": "UI"}]}
    assert props["Done"] == {"checkbox": False}
    texts = body["children"][1]["paragraph"]["rich_text"]
    assert [len(t["text"]["content"]) for t in texts] == [2000, 500]  # Notion's 2000-character limit



def test_cards_show_the_descriptive_text_and_the_date():
    from notion_feed_reader.notes import card_text
    types = {"Version": "text", "Description": "text", "Date": "date", "Status": "status"}
    feed = Feed(id="db", title="Release Notes", property_names=list(types), property_types=types)
    entry = Entry(id="e1", title="Version 2.5.0", properties={
        "Version": "2.5.0", "Description": "## Fixes\n- **Bulk upload** works with large files", "Date": "2026-10-21",
        "Status": "In progress"})
    assert card_text(feed, entry) == ("Version 2.5.0", "Fixes · Bulk upload works with large files",
                                      "2026-10-21 · In progress")
    bare = Entry(id="e2", title="", properties={}, blocks=[Block(type="paragraph", rich_text=[RichText("Body " * 40)])])
    title, snippet, details = card_text(feed, bare)
    assert title == "Untitled" and snippet.endswith("…") and len(snippet) <= 140 and details == ""
    from notion_feed_reader.notes import card_parts
    assert card_parts(feed, entry)[2:] == ("2026-10-21", "In progress")  # date and status apart, for the label


def test_card_labels_show_the_date_status_and_other_choice_fields():
    from notion_feed_reader.notes import MAX_CARD_LABELS, card_labels
    types = {"Date": "date", "Status": "status", "Area": "select", "Tags": "multi_select", "Notes": "text"}
    feed = Feed(id="db", title="Acme Corp", property_names=list(types), property_types=types)
    entry = Entry(id="e1", title="Kick-off", properties={
        "Date": "2026-10-21", "Status": "Done", "Area": "Sales", "Tags": "UI, API, UI", "Notes": "long text"})
    assert card_labels(feed, entry, "2026-10-21", "Done") == [
        ("date", "2026-10-21"), ("status", "Done"), ("tag", "Sales"), ("tag", "UI"), ("tag", "API")]
    many = Entry(id="e2", title="x", properties={"Tags": ", ".join(f"T{i}" for i in range(20))})
    assert len(card_labels(feed, many, "", "")) == MAX_CARD_LABELS
    assert card_labels(feed, Entry(id="e3", title="x", properties={}), "", "") == []


def test_card_text_wraps_and_labels_flow_onto_more_rows_when_narrow():
    from notion_feed_reader.notes import flow_rows, wrap_words
    measure = len  # one pixel per character
    assert wrap_words("Quarterly planning with Acme Corp", measure, 20, 2) == ["Quarterly planning", "with Acme Corp"]
    assert wrap_words("Quarterly planning with Acme Corp", measure, 40, 2) == ["Quarterly planning with Acme Corp"]
    cut = wrap_words("one two three four five six", measure, 9, 2)
    assert cut == ["one two", "three…"] and all(len(l) <= 9 for l in cut)
    assert wrap_words("Supercalifragilistic", measure, 8, 2) == ["Superca…"]  # a too-long word is cut
    assert wrap_words("", measure, 10, 2) == []
    assert flow_rows([50, 40, 30], 200, 6) == [[0, 1, 2]]          # wide pane: one row
    assert flow_rows([50, 40, 30], 100, 6) == [[0, 1], [2]]        # narrow pane: the rest moves down
    assert flow_rows([150, 40], 100, 6) == [[0], [1]]               # too wide for a row: a row of its own
    assert flow_rows([], 100, 6) == []


def test_notion_errors_say_what_was_wrong_and_old_endpoints_are_not_used(monkeypatch):
    """A rejected save shows Notion's debugMessage; a 404 from the new endpoint falls back to saveTransactions."""
    import requests
    from notion_feed_reader.notion import NotionError

    class Resp:
        def __init__(self, status, body):
            self.status_code, self._body, self.headers, self.text = status, body, {}, str(body)

        def json(self):
            return self._body

    c, _ = _internal()
    del c._post  # use the real request code with a fake HTTP session
    calls = []

    def fake_post(url, json=None, timeout=None, headers=None):
        calls.append(url.rsplit("/", 1)[1])
        if url.endswith("saveTransactionsFanout"):
            return Resp(404, {"message": "Not found"})
        return Resp(400, {"message": "Something went wrong.", "name": "ValidationError",
                          "debugMessage": "Block property value updates must use high-level property operations."})
    monkeypatch.setattr(c.session, "post", fake_post)
    with pytest.raises(NotionError, match="high-level property operations") as err:
        c.create_note(_feed(), NoteDraft("x"))
    assert calls == ["saveTransactionsFanout", "saveTransactions"] and "submitTransaction" not in str(err.value)


def test_pictures_keep_their_captions_through_the_editor():
    from notion_feed_reader.notes import keep_image_captions
    original = [Block(type="image", url="https://x/a.png", caption=[RichText("Chart")])]
    edited = [Block(type="paragraph", rich_text=[RichText("Intro")]), Block(type="image", url="https://x/a.png"),
              Block(type="image", url="file:///C:/new.png")]
    out = keep_image_captions(edited, original)
    assert out[1].caption[0].text == "Chart" and out[2].caption == []


def test_card_spacing_follows_the_pane_width_and_the_text_size():
    from notion_feed_reader.notes import card_spacing
    narrow, normal, wide = card_spacing(280, 17), card_spacing(400, 17), card_spacing(800, 17)
    assert narrow.pad < normal.pad < wide.pad and narrow.margin < wide.margin and narrow.gap <= normal.gap
    hi_dpi = card_spacing(600, 26)           # 150 % scaling: same pane in 100 %-pixels is 400 wide
    assert hi_dpi.pad == round(normal.pad * 26 / 17) and hi_dpi.radius > normal.radius
    assert card_spacing(10, 1).pad > 0       # never collapses

