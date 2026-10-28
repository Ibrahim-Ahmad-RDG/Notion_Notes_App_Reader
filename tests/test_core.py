from notion_feed_reader.export import write_per_entry, write_single
from notion_feed_reader.export.html import feed_to_html
from notion_feed_reader.export.markdown import feed_to_md, rich
from notion_feed_reader.models import Entry, RichText
from notion_feed_reader.notion.ids import extract_id
from notion_feed_reader.notion.internal import InternalNotionClient, unwrap

PAGE = "11111111-1111-1111-1111-111111111111"
ROW = "22222222-2222-2222-2222-222222222222"


def _rec(value, new_shape=True):
    return {"spaceId": "s", "value": {"value": value, "role": "reader"}} if new_shape else {"role": "reader", "value": value}


def test_extract_id_variants():
    assert extract_id("https://www.notion.so/altodata/Release-Notes-0123456789abcdef0123456789abcdef?v=fedcba9876543210fedcba9876543210") \
        == "01234567-89ab-cdef-0123-456789abcdef"
    assert extract_id("0123456789abcdef0123456789abcdef") == "01234567-89ab-cdef-0123-456789abcdef"
    assert extract_id("https://altodata.notion.site/01234567-89ab-cdef-0123-456789abcdef") \
        == "01234567-89ab-cdef-0123-456789abcdef"
    assert extract_id("not a url") is None


def test_unwrap_both_shapes():
    assert unwrap(_rec({"id": "x"}))["id"] == "x"
    assert unwrap(_rec({"id": "x"}, new_shape=False))["id"] == "x"
    # Shape Notion returns for a block that does not exist / is not shared with you.
    assert unwrap({"spaceId": "s", "value": {"role": "editor"}}) is None


def _client_with_page():
    c = InternalNotionClient("dummy-token")
    blocks = {
        PAGE: {"id": PAGE, "type": "page", "space_id": "s", "content": ["h", "b1", "b2", "n1", "n2", "code", "tbl", "col"],
               "properties": {"title": [["DW Release 2.4.0"]]}},
        "h": {"id": "h", "type": "header", "properties": {"title": [["What's new"]]}},
        "b1": {"id": "b1", "type": "bulleted_list", "properties": {"title": [["Bold", [["b"]]], [" and "], ["link", [["a", "https://example.com"]]]]}},
        "b2": {"id": "b2", "type": "bulleted_list", "properties": {"title": [["Fixed warrant_id bug"]]}, "content": ["b2c"]},
        "b2c": {"id": "b2c", "type": "bulleted_list", "properties": {"title": [["nested"]]}},
        "n1": {"id": "n1", "type": "numbered_list", "properties": {"title": [["first"]]}},
        "n2": {"id": "n2", "type": "numbered_list", "properties": {"title": [["second"]]}},
        "code": {"id": "code", "type": "code", "properties": {"title": [["SELECT 1;"]], "language": [["SQL"]]}},
        "tbl": {"id": "tbl", "type": "table", "content": ["r1", "r2"],
                "format": {"table_block_column_order": ["a", "b"], "table_block_column_header": True}},
        "r1": {"id": "r1", "type": "table_row", "properties": {"a": [["Ticket"]], "b": [["Status"]]}},
        "r2": {"id": "r2", "type": "table_row", "properties": {"a": [["DW-12"]], "b": [["Done | shipped"]]}},
        "col": {"id": "col", "type": "column_list", "content": ["c1"]},
        "c1": {"id": "c1", "type": "column", "content": ["c1t"]},
        "c1t": {"id": "c1t", "type": "text", "properties": {"title": [["inside column"]]}},
    }
    c.store.merge({"block": {k: _rec(v, new_shape=(i % 2 == 0)) for i, (k, v) in enumerate(blocks.items())}})
    return c


def test_internal_block_conversion():
    c = _client_with_page()
    blocks = c.convert_children(c.store.block(PAGE))
    types = [b.type for b in blocks]
    assert types == ["heading_1", "bulleted_list_item", "bulleted_list_item", "numbered_list_item",
                     "numbered_list_item", "code", "table", "paragraph"]
    assert blocks[1].rich_text[0].bold and blocks[1].rich_text[2].href == "https://example.com"
    assert blocks[2].children[0].rich_text[0].text == "nested"
    assert blocks[5].language == "SQL"
    assert blocks[6].has_header_row and len(blocks[6].rows) == 2


def test_markdown_and_html_render():
    c = _client_with_page()
    entry = Entry(id=PAGE, title="DW Release 2.4.0", url="https://www.notion.so/x",
                  properties={"Version": "2.4.0", "Release date": "2026-09-30"},
                  blocks=c.convert_children(c.store.block(PAGE)))
    md = feed_to_md("DW Release Notes", [entry], property_order=["Version", "Release date"])
    assert "## DW Release 2\\.4\\.0" not in md  # dots are not escaped
    assert "## DW Release 2.4.0" in md
    assert "### What's new" in md  # body headings shifted below the entry heading
    assert "- **Bold** and [link](https://example.com)" in md
    assert "warrant\\_id" in md
    assert "    - nested" in md or "  - nested" in md
    assert "1. first\n2. second" in md
    assert "```sql\nSELECT 1;\n```" in md
    assert "| DW-12 | Done \\| shipped |" in md
    assert "- **Version:** 2.4.0" in md

    page = feed_to_html("DW Release Notes", [entry])
    assert page.startswith("<!doctype html>")
    assert "<ol><li>first</li><li>second</li></ol>" in page
    assert "<thead><tr><th>Ticket</th><th>Status</th></tr></thead>" in page
    assert "<strong>Bold</strong>" in page


def test_rich_whitespace_outside_markers():
    assert rich([RichText("bold ", bold=True), RichText("text")]) == "**bold** text"


def test_database_feed(monkeypatch):
    c = InternalNotionClient("dummy-token")
    db = "33333333-3333-3333-3333-333333333333"
    c.store.merge({
        "block": {
            db: _rec({"id": db, "type": "collection_view_page", "collection_id": "coll", "view_ids": ["view"], "space_id": "s"}),
            ROW: _rec({"id": ROW, "type": "page", "space_id": "s", "created_time": 1727000000000,
                       "properties": {"title": [["Release 1.0"]], "ver": [["1.0"]],
                                      "dt": [["‣", [["d", {"type": "date", "start_date": "2026-09-01"}]]]],
                                      "tags": [["Hotfix,Security"]]}}),
        },
        "collection": {"coll": _rec({"id": "coll", "name": [["DW Release Notes"]], "space_id": "s", "schema": {
            "title": {"name": "Name", "type": "title"},
            "ver": {"name": "Version", "type": "text"},
            "dt": {"name": "Release date", "type": "date"},
            "tags": {"name": "Tags", "type": "multi_select"},
        }})},
        "collection_view": {"view": _rec({"id": "view", "format": {"table_properties": [
            {"property": "dt", "visible": True}, {"property": "ver", "visible": True}]}})},
    })
    monkeypatch.setattr(c, "_query_collection", lambda *a, **k: [ROW])
    monkeypatch.setattr(c, "_post", lambda *a, **k: {})
    feed = c.load_feed(db)
    assert feed.title == "DW Release Notes"
    assert feed.property_names == ["Release date", "Version", "Tags"]
    e = feed.entries[0]
    assert e.title == "Release 1.0"
    assert e.properties == {"Release date": "2026-09-01", "Version": "1.0", "Tags": "Hotfix,Security"}


def test_whoami_falls_back_to_other_host(monkeypatch):
    from notion_feed_reader.notion import AuthError

    c = InternalNotionClient("tok", host="https://app.notion.com")
    calls = []

    def fake_post(endpoint, payload):
        calls.append(c.host)
        if c.host == "https://app.notion.com":
            raise AuthError("nope")
        c.store.merge({"notion_user": {"u1": _rec({"id": "u1", "name": "Ibrahim", "email": "i@example.com"})}})
        return {"recordMap": {"notion_user": {"u1": {}}}}

    monkeypatch.setattr(c, "_post", fake_post)
    assert c.whoami() == "Ibrahim <i@example.com>"
    assert calls == ["https://app.notion.com", "https://www.notion.so"]
    assert c.host == "https://www.notion.so" and c.user_id == "u1"


def test_write_files(tmp_path):
    entries = [Entry(id="a", title="Release: 1/2", blocks=[]), Entry(id="b", title="Release: 1/2", blocks=[])]
    p = write_single(tmp_path / "notes", "html", "Notes", entries)
    assert p.suffix == ".html" and p.read_text(encoding="utf-8").startswith("<!doctype html>")
    files = write_per_entry(tmp_path / "out", "markdown", "Notes", entries)
    names = sorted(f.name for f in files)
    assert names == ["README.md", "Release 12 (2).md", "Release 12.md"]


def test_account_name_and_email_are_split_for_the_sidebar():
    from notion_feed_reader.auth import split_account
    assert split_account("Alex Example <alex@example.com>") == ("Alex Example", "alex@example.com")
    assert split_account("alex@example.com") == ("alex@example.com", "")  # shown once
    assert split_account("Acme bot (Acme Corp)") == ("Acme bot (Acme Corp)", "")  # an integration
    assert split_account("") == ("", "")
