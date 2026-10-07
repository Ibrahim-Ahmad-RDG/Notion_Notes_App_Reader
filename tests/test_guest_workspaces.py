"""Guest workspaces as Notion reports them (shapes taken from a real guest account)."""
from notion_feed_reader.notion.internal import InternalNotionClient

USER = "u1"
OWN = "11111111-1111-1111-1111-111111111111"
GUEST = "22222222-2222-2222-2222-222222222222"
DB1, DB2, PAGE = ("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
                  "cccccccc-cccc-cccc-cccc-cccccccccccc")


def _rec(value):
    return {"spaceId": value.get("space_id", ""), "value": {"value": value, "role": "reader"}}


def _client(own_space=True):
    c = InternalNotionClient("tok", USER)
    calls = []

    def post(endpoint, payload):
        calls.append(endpoint)
        if endpoint == "getSpaces":
            record_map = {"space_view": {
                "v1": _rec({"id": "v1", "space_id": GUEST, "parent_table": "user_root", "joined": True}),
            }}
            if own_space:
                record_map["space"] = {OWN: _rec({"id": OWN, "name": "My workspace",
                                                  "permissions": [{"user_id": USER, "role": "editor"}]})}
                record_map["space_view"]["v2"] = _rec({"id": "v2", "space_id": OWN})
            c.store.merge(record_map)
            return {USER: record_map}
        if endpoint == "getPublicSpaceData":
            assert payload == {"spaceIds": [GUEST], "type": "space-ids"}
            return {"results": [{"id": GUEST, "name": "Altodata", "icon": "🅰"}]}
        if endpoint == "syncRecordValues":
            # A guest cannot read the workspace record: role only, no value.
            if payload["requests"][0]["pointer"]["table"] == "space":
                c.store.merge({"space": {GUEST: {"spaceId": GUEST, "value": {"role": "none"}}}})
            return {}
        if endpoint == "getUserSharedPagesInSpace":
            c.store.merge({"block": {
                DB1: _rec({"id": DB1, "type": "collection_view_page", "space_id": GUEST, "collection_id": "c1"}),
                DB2: _rec({"id": DB2, "type": "collection_view_page", "space_id": GUEST, "collection_id": "c2"}),
                PAGE: _rec({"id": PAGE, "type": "page", "space_id": GUEST,
                            "properties": {"title": [["DW Overview"]]}}),
            }, "collection": {
                "c1": _rec({"id": "c1", "name": [["DW Release Notes"]], "space_id": GUEST}),
                "c2": _rec({"id": "c2", "name": [["DW Known Issues"]], "space_id": GUEST}),
            }})
            return {"pages": [DB1, DB2, PAGE]}  # plain ids, as Notion returns them today
        return {}

    c._post = post
    return c, calls


def test_guest_workspace_found_from_membership_link():
    c, _ = _client()
    nodes = c.list_workspaces()
    assert [(n.title, n.is_guest) for n in nodes] == [("My workspace", False), ("Altodata", True)]
    assert nodes[1].icon == "🅰" and nodes[1].id == GUEST


def test_guest_only_account():
    c, _ = _client(own_space=False)
    assert [(n.title, n.is_guest) for n in c.list_workspaces()] == [("Altodata", True)]


def test_shared_pages_returned_as_plain_ids_are_listed():
    c, _ = _client()
    guest = [n for n in c.list_workspaces() if n.is_guest][0]
    children = c.list_children(guest)
    assert [(n.title, n.kind) for n in children] == [
        ("DW Release Notes", "database"), ("DW Known Issues", "database"), ("DW Overview", "page")]


def test_space_name_falls_back_to_public_info_and_is_cached():
    c, calls = _client()
    assert c.space_name(GUEST) == "Altodata"
    assert c.space_name(GUEST) == "Altodata"
    assert calls.count("getPublicSpaceData") == 1
