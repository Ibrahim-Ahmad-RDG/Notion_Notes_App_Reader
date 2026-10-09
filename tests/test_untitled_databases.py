"""Database titles must resolve on first sight, not only after some other page has been loaded."""
from notion_feed_reader.notion.internal import InternalNotionClient

SPACE = "22222222-2222-2222-2222-222222222222"
DB = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
PARENT = "cccccccc-cccc-cccc-cccc-cccccccccccc"


def _rec(value):
    return {"spaceId": SPACE, "value": {"value": value, "role": "reader"}}


def _client(records_by_sync: dict, chunk: dict = None, need_space: bool = True):
    """A client whose API returns ``records_by_sync`` from syncRecordValues (only with a spaceId when
    ``need_space``, as for guests) and ``chunk`` from loadPageChunk."""
    c = InternalNotionClient("tok", "u1")
    calls = []

    def post(endpoint, payload):
        calls.append((endpoint, payload))
        if endpoint == "syncRecordValues":
            out = {}
            for r in payload["requests"]:
                pointer = r.get("pointer") or r
                if need_space and pointer.get("spaceId") != SPACE:
                    continue  # a guest gets nothing back without the workspace id
                rec = records_by_sync.get((pointer["table"], pointer["id"]))
                if rec:
                    out.setdefault(pointer["table"], {})[pointer["id"]] = _rec(rec)
            c.store.merge(out)
            return {"recordMap": out}
        if endpoint == "loadPageChunk" and chunk and payload["pageId"] in (DB, PARENT):
            record_map = {table: {rid: _rec(v) for rid, v in recs.items()} for table, recs in chunk.items()}
            c.store.merge(record_map)
            return {"recordMap": record_map, "cursor": {"stack": []}}
        return {}

    c._post = post
    return c, calls


def _db_block(**extra):
    return {"id": DB, "type": "collection_view_page", "space_id": SPACE, "parent_id": PARENT, **extra}


def test_linked_database_title_comes_from_its_view():
    c, _ = _client({("collection_view", "v1"): {"id": "v1", "format": {"collection_pointer":
                                                                         {"id": "c1", "spaceId": SPACE}}},
                    ("collection", "c1"): {"id": "c1", "name": [["Release Notes"]], "space_id": SPACE}})
    c.store.merge({"block": {DB: _rec(_db_block(view_ids=["v1"]))}})
    assert c.block_title(c.store.block(DB)) == "Release Notes"
    nodes = c._nodes_for([DB], SPACE)
    assert [n.title for n in nodes] == ["Release Notes"]


def test_guest_collection_is_fetched_with_the_workspace_id():
    c, calls = _client({("collection", "c1"): {"id": "c1", "name": [["Known Issues"]], "space_id": SPACE}})
    c.store.merge({"block": {DB: _rec(_db_block(collection_id="c1"))}})
    assert c.block_title(c.store.block(DB)) == "Known Issues"
    pointers = [r["pointer"] for e, p in calls if e == "syncRecordValues" for r in p["requests"]]
    assert {"table": "collection", "id": "c1", "spaceId": SPACE} in pointers


def test_title_falls_back_to_the_database_page_chunk():
    # Records only reachable through the database's own page chunk (what loading another page did).
    c, calls = _client({}, chunk={"collection_view": {"v1": {"id": "v1", "format": {
        "collection_pointer": {"id": "c1", "spaceId": SPACE}}}},
        "collection": {"c1": {"id": "c1", "name": [["Meeting Notes"]], "space_id": SPACE}}})
    c.store.merge({"block": {DB: _rec(_db_block(view_ids=["v1"]))}})
    assert c.block_title(c.store.block(DB)) == "Meeting Notes"
    assert ("loadPageChunk", DB) in [(e, p.get("pageId")) for e, p in calls]


def test_unreadable_database_is_still_listed():
    c, _ = _client({})
    c.store.merge({"block": {DB: _rec(_db_block(view_ids=["v1"]))}})
    assert c.block_title(c.store.block(DB)) == ""
    assert [n.title for n in c._nodes_for([DB], SPACE)] == ["Untitled database"]


def test_guest_editor_names_are_fetched_with_the_workspace_id():
    page = "dddddddd-dddd-dddd-dddd-dddddddddddd"
    c, _ = _client({("notion_user", "u9"): {"id": "u9", "name": "Sam Lee"}})
    c.store.merge({"block": {page: _rec({"id": page, "type": "page", "space_id": SPACE,
                                         "properties": {"title": [["Overview"]]},
                                         "last_edited_by_id": "u9", "created_by_id": "u9"})}})
    nodes = c._nodes_for([page], SPACE)
    assert nodes[0].last_edited_by == "Sam Lee"


LINKED = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"
SECRET = "ffffffff-ffff-ffff-ffff-ffffffffffff"


def test_fields_linking_to_other_pages_show_their_titles():
    """Relations and page mentions hold only the other page's id: its title is fetched, not "Untitled"."""
    c, calls = _client({("block", LINKED): {"id": LINKED, "type": "page", "space_id": SPACE,
                                            "properties": {"title": [["Login service"]]}}})
    row = {"id": "r1", "type": "page", "space_id": SPACE, "properties": {
        "rel": [["‣", [["p", LINKED, SPACE]]]],
        "txt": [["Fixed in "], ["‣", [["p", LINKED, SPACE]]], [" and "], ["‣", [["p", SECRET, SPACE]]]],
    }}
    c._load_linked_pages([row], SPACE)
    syncs = [e for e, p in calls if e == "syncRecordValues"]
    assert len(syncs) == 1  # one batch for the whole database
    assert c.property_value({"type": "relation"}, row["properties"]["rel"], row) == "Login service"
    text = c.property_value({"type": "text"}, row["properties"]["txt"], row)
    assert text == "Fixed in Login service and Linked page"  # SECRET is not shared with this account
    assert "Untitled" not in text
    runs = c.rich_text(row["properties"]["txt"])
    assert runs[1].href and runs[1].href.endswith(LINKED.replace("-", ""))
    before = len(calls)
    c.rich_text(row["properties"]["txt"])
    assert len(calls) == before  # an unshared page is not asked for again and again


def test_mention_in_page_content_is_fetched_on_demand():
    c, _ = _client({("block", LINKED): {"id": LINKED, "type": "page", "space_id": SPACE,
                                        "properties": {"title": [["Runbook"]]}}})
    runs = c.rich_text([["See "], ["‣", [["p", LINKED, SPACE]]]])
    assert [r.text for r in runs] == ["See ", "Runbook"]
