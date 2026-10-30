"""Client for Notion's internal web API (https://www.notion.so/api/v3).

This is the API the Notion web app itself uses. It is authenticated with the
``token_v2`` session cookie that Notion sets when you log in, so it can see
everything *you* can see - including pages shared with you as a guest in
another organisation's workspace. The official public API
cannot do that, because guests cannot add integrations to someone else's
workspace.

The internal API is undocumented and Notion changes response shapes from time
to time, so every parser here is deliberately tolerant.
"""
from __future__ import annotations

import time
from typing import Any, Iterable, Optional
from urllib.parse import quote

import requests

from notion_feed_reader.models import Block, Entry, Feed, RichText, TreeNode, plain_text
from notion_feed_reader.notion import AuthError, NetworkError, NotionError
from notion_feed_reader.notion.ids import from_millis, page_url, to_uuid
from notion_feed_reader.notion.internal_write import InternalWriter

# Notion moved its web app to app.notion.com in 2026; www.notion.so still serves
# the same API. A session cookie is tried against its own host first.
HOSTS = ("https://app.notion.com", "https://www.notion.so")
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
)

PAGE_TYPES = {"page"}
DATABASE_TYPES = {"collection_view_page", "collection_view"}

_BLOCK_TYPE_MAP = {
    "text": "paragraph",
    "header": "heading_1",
    "sub_header": "heading_2",
    "sub_sub_header": "heading_3",
    "bulleted_list": "bulleted_list_item",
    "numbered_list": "numbered_list_item",
    "to_do": "to_do",
    "toggle": "toggle",
    "quote": "quote",
    "callout": "callout",
    "code": "code",
    "divider": "divider",
    "equation": "equation",
    "bookmark": "bookmark",
    "image": "image",
}
_FILE_TYPES = {"video", "file", "pdf", "audio"}
_EMBED_TYPES = {"embed", "figma", "gist", "maps", "codepen", "drive", "tweet", "typeform",
                "miro", "loom", "excalidraw", "whimsical", "invision", "framer", "sketch"}
_FLATTEN_TYPES = {"column_list", "column", "transclusion_container"}
_SKIP_TYPES = {"breadcrumb", "table_of_contents", "factory", "button"}


def unwrap(record: Any) -> Optional[dict]:
    """Return the record value from either the old or the new recordMap shape.

    old: {"role": "reader", "value": {...}}
    new: {"spaceId": "...", "value": {"value": {...}, "role": "reader"}}
    missing / no access: {"spaceId": "...", "value": {"role": "..."}}  -> None
    """
    if not isinstance(record, dict):
        return None
    value = record.get("value")
    if not isinstance(value, dict):
        return None
    if "id" in value:
        return value
    inner = value.get("value")
    return inner if isinstance(inner, dict) and "id" in inner else None


def record_role(record: Any) -> str:
    if not isinstance(record, dict):
        return ""
    if "role" in record:
        return record.get("role") or ""
    value = record.get("value")
    if isinstance(value, dict):
        return value.get("role") or ""
    return ""


class RecordStore:
    """Accumulates records from every recordMap the API returns."""

    def __init__(self) -> None:
        self.tables: dict[str, dict[str, dict]] = {}
        self.roles: dict[tuple[str, str], str] = {}

    def merge(self, record_map: Optional[dict]) -> None:
        if not isinstance(record_map, dict):
            return
        for table, records in record_map.items():
            if not isinstance(records, dict) or table == "__version__":
                continue
            bucket = self.tables.setdefault(table, {})
            for rid, rec in records.items():
                value = unwrap(rec)
                if value is not None:
                    bucket[rid] = value
                    self.roles[(table, rid)] = record_role(rec)

    def get(self, table: str, rid: str) -> Optional[dict]:
        return self.tables.get(table, {}).get(rid)

    def block(self, rid: str) -> Optional[dict]:
        return self.get("block", rid)

    def all(self, table: str) -> dict[str, dict]:
        return self.tables.get(table, {})


class InternalNotionClient(InternalWriter):
    def __init__(self, token_v2: str, user_id: str = "", host: str = "", timeout: float = 30.0) -> None:
        if not token_v2:
            raise AuthError("No token_v2 session cookie supplied.")
        self.user_id = user_id
        self.host = host.rstrip("/") or HOSTS[0]
        self._public_spaces: dict[str, dict] = {}  # workspace id -> public info (name, icon)
        self._unreadable: set[str] = set()  # linked pages Notion would not return (not shared with you)
        self.timeout = timeout
        self.store = RecordStore()
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": USER_AGENT,
            "Content-Type": "application/json",
            "Accept": "application/json",
        })
        # No cookie domain: the session is sent to whichever Notion host is in use.
        self.session.cookies.set("token_v2", token_v2)
        if user_id:
            self.session.cookies.set("notion_user_id", user_id)
            self.session.headers["x-notion-active-user-header"] = user_id

    # ------------------------------------------------------------------ HTTP
    def _post(self, endpoint: str, payload: dict, retries: int = 4, headers: Optional[dict] = None) -> dict:
        delay = 1.0
        for attempt in range(retries + 1):
            try:
                resp = self.session.post(f"{self.host}/api/v3/{endpoint}", json=payload, timeout=self.timeout,
                                         headers=headers)
            except requests.RequestException as exc:
                # No connection at all: one retry is enough (offline, saved copies take over quickly).
                if attempt == retries or (isinstance(exc, requests.ConnectionError) and attempt >= 1):
                    raise NetworkError(f"Network error calling {endpoint}: {exc}") from exc
                time.sleep(delay)
                delay *= 2
                continue
            if resp.status_code in (401, 403):
                raise AuthError("Notion rejected the session (expired or signed out). Please sign in again.")
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                retry_after = resp.headers.get("Retry-After")
                time.sleep(float(retry_after) if retry_after and retry_after.isdigit() else delay)
                delay *= 2
                continue
            if resp.status_code >= 400:
                msg = resp.text[:300]
                try:
                    body = resp.json()
                    # "message" is generic ("Something went wrong."); "debugMessage" says what Notion objected to.
                    parts = [str(body.get(k)) for k in ("message", "name", "debugMessage") if body.get(k)]
                    msg = " | ".join(dict.fromkeys(parts)) or msg
                except (ValueError, AttributeError):
                    pass
                raise NotionError(f"{endpoint} failed ({resp.status_code}): {msg}")
            try:
                data = resp.json()
            except ValueError as exc:
                raise NotionError(f"{endpoint} returned non-JSON response") from exc
            if isinstance(data, dict):
                self.store.merge(data.get("recordMap"))
            return data
        raise NotionError(f"{endpoint} failed after retries")

    # -------------------------------------------------------------- records
    def sync_records(self, table: str, ids: Iterable[str], space_id: str = "") -> None:
        """Fetch records not already in the store."""
        missing = [i for i in dict.fromkeys(ids) if i and self.store.get(table, i) is None]
        for start in range(0, len(missing), 100):
            chunk = missing[start:start + 100]
            requests_new = []
            for rid in chunk:
                pointer = {"table": table, "id": rid}
                sid = space_id or self._space_of(rid)
                if sid:
                    pointer["spaceId"] = sid
                requests_new.append({"pointer": pointer, "version": -1})
            try:
                self._post("syncRecordValues", {"requests": requests_new})
            except AuthError:
                raise
            except NotionError:
                # Older payload shape.
                self._post("syncRecordValues", {
                    "requests": [{"table": table, "id": rid, "version": -1} for rid in chunk]
                })

    def _space_of(self, rid: str) -> str:
        for table in ("block", "collection", "collection_view"):
            rec = self.store.get(table, rid)
            if rec and rec.get("space_id"):
                return rec["space_id"]
        return ""

    def get_block(self, block_id: str) -> Optional[dict]:
        self.sync_records("block", [block_id])
        return self.store.block(block_id)

    def load_page_chunks(self, page_id: str, max_chunks: int = 50) -> None:
        cursor: dict = {"stack": []}
        for chunk_number in range(max_chunks):
            try:
                data = self._post("loadPageChunk", {
                    "pageId": page_id, "limit": 100, "cursor": cursor,
                    "chunkNumber": chunk_number, "verticalColumns": False,
                })
            except AuthError:
                raise
            except NotionError:
                # loadPageChunk unavailable - rely on syncRecordValues below.
                return
            cursor = data.get("cursor") or {"stack": []}
            if not cursor.get("stack"):
                return

    def _ensure_tree(self, root_id: str, max_depth: int = 12) -> None:
        """Make sure every descendant block (excluding sub-pages) is loaded."""
        frontier = [root_id]
        for _ in range(max_depth):
            needed: list[str] = []
            next_frontier: list[str] = []
            for bid in frontier:
                block = self.store.block(bid)
                if not block:
                    continue
                for child in block.get("content") or []:
                    next_frontier.append(child)
                    if self.store.block(child) is None:
                        needed.append(child)
                ref = (block.get("format") or {}).get("transclusion_reference_pointer") or {}
                if block.get("type") == "transclusion_reference" and ref.get("id"):
                    next_frontier.append(ref["id"])
                    if self.store.block(ref["id"]) is None:
                        needed.append(ref["id"])
            if needed:
                self.sync_records("block", needed, self._space_of(root_id))
            # Do not descend into sub-pages or databases; they are separate documents.
            frontier = [
                b for b in next_frontier
                if (self.store.block(b) or {}).get("type") not in PAGE_TYPES | DATABASE_TYPES
            ]
            if not frontier:
                return

    # ------------------------------------------------------------ identity
    def whoami(self) -> str:
        """Check the session, switching to the other Notion host if this one rejects it."""
        hosts = [self.host] + [h for h in HOSTS if h != self.host]
        for i, host in enumerate(hosts):
            self.host = host
            try:
                data = self._post("loadUserContent", {})
                break
            except AuthError:
                if i == len(hosts) - 1:
                    raise
        users = (data.get("recordMap") or {}).get("notion_user") or {}
        if not self.user_id and users:
            self.user_id = next(iter(users))
            self.session.headers["x-notion-active-user-header"] = self.user_id
        user = self.store.get("notion_user", self.user_id) or {}
        name = user.get("name") or " ".join(
            filter(None, [user.get("given_name"), user.get("family_name")])
        )
        email = user.get("email", "")
        return f"{name} <{email}>" if name and email else (name or email or "Notion user")

    def profile_photo(self) -> str:
        """The address of your Notion profile photo ("" when you have none); call after whoami()."""
        user = self.store.get("notion_user", self.user_id) or {}
        url = user.get("profile_photo") or ""
        return f"{self.host}{url}" if url.startswith("/") else url

    def user_name(self, uid: str) -> str:
        user = self.store.get("notion_user", uid)
        if user is None:
            try:
                self.sync_records("notion_user", [uid])
            except NotionError:
                pass
            user = self.store.get("notion_user", uid)
        if not user:
            return uid
        return user.get("name") or " ".join(
            filter(None, [user.get("given_name"), user.get("family_name")])
        ) or user.get("email") or uid

    def _load_users(self, blocks: list[dict]) -> None:
        """Fetch the people who created or last edited ``blocks`` in one request."""
        # Grouped by workspace: guests only get people's names back when the workspace id is sent.
        by_space: dict[str, set[str]] = {}
        for b in blocks:
            for k in ("created_by_id", "last_edited_by_id"):
                uid = b.get(k)
                if uid and self.store.get("notion_user", uid) is None:
                    by_space.setdefault(b.get("space_id", ""), set()).add(uid)
        for space_id, uids in by_space.items():
            try:
                self.sync_records("notion_user", sorted(uids), space_id)
            except AuthError:
                raise
            except NotionError:
                pass

    def _person(self, block: dict, key: str) -> str:
        """A block's creator or last editor by name; "" when Notion does not share it."""
        uid = block.get(key) or ""
        if not uid or self.store.get("notion_user", uid) is None:
            return ""
        name = self.user_name(uid)
        return "" if name == uid else name

    # ----------------------------------------------------------- workspace
    def list_workspaces(self) -> list[TreeNode]:
        """Workspaces you are a member of, plus workspaces you are a guest in.

        Guests cannot read another organisation's workspace record, so getSpaces
        returns no "space" record for it - only the user's "space_view" (membership
        link). Those workspaces are named from Notion's public workspace info.
        """
        data = self._post("getSpaces", {})
        nodes: dict[str, TreeNode] = {}
        linked: list[str] = []
        for uid, record_map in (data or {}).items():
            if not isinstance(record_map, dict):
                continue
            if self.user_id and uid != self.user_id:
                continue
            self.store.merge(record_map)
            for sid, rec in (record_map.get("space") or {}).items():
                space = unwrap(rec)
                if not space:
                    continue
                nodes[sid] = TreeNode(
                    id=sid,
                    title=space.get("name") or "Untitled workspace",
                    kind="workspace",
                    icon=_icon(space.get("icon")),
                    space_id=sid,
                    is_guest=self._is_guest(space, record_role(rec)),
                )
            for rec in (record_map.get("space_view") or {}).values():
                view = unwrap(rec)
                if view and view.get("alive") is not False and view.get("space_id"):
                    linked.append(view["space_id"])

        guest_ids = [sid for sid in dict.fromkeys(linked) if sid not in nodes]
        info = self.public_space_info(guest_ids)
        for sid in guest_ids:
            public = info.get(sid, {})
            nodes[sid] = TreeNode(id=sid, title=public.get("name") or "Shared workspace", kind="workspace",
                                  icon=_icon(public.get("icon")), space_id=sid, is_guest=True)
        return sorted(nodes.values(), key=lambda n: (n.is_guest, n.title.lower()))

    def public_space_info(self, space_ids: list[str]) -> dict[str, dict]:
        """Name/icon of workspaces you cannot read directly (e.g. as a guest), by id."""
        cache = self._public_spaces
        missing = [s for s in space_ids if s and s not in cache]
        if missing:
            try:
                data = self._post("getPublicSpaceData", {"spaceIds": missing, "type": "space-ids"})
                for n, result in enumerate(data.get("results") or []):
                    if isinstance(result, dict):
                        sid = result.get("id") or (missing[n] if n < len(missing) else "")
                        cache[sid] = result
            except AuthError:
                raise
            except NotionError:
                pass
        return {s: cache[s] for s in space_ids if s in cache}

    def _is_guest(self, space: dict, role: str) -> bool:
        perms = space.get("permissions")
        if isinstance(perms, list) and perms and self.user_id:
            return not any(p.get("user_id") == self.user_id for p in perms if isinstance(p, dict))
        # Members get editor/read_and_write on the space record; guests do not.
        return role in ("reader", "comment_only", "none", "")

    def list_children(self, node: TreeNode) -> list[TreeNode]:
        if node.kind == "workspace":
            return self._space_children(node)
        if node.kind == "teamspace":
            team = self.store.get("team", node.id) or {}
            return self._nodes_for(team.get("pages") or [], node.space_id)
        if node.kind == "page":
            self.load_page_chunks(node.id)
            block = self.get_block(node.id) or {}
            self.sync_records("block", block.get("content") or [], node.space_id)
            return self._nodes_for(block.get("content") or [], node.space_id)
        return []

    def _space_children(self, node: TreeNode) -> list[TreeNode]:
        sid = node.id
        self.sync_records("space", [sid], sid)
        space = self.store.get("space", sid) or {}
        result: list[TreeNode] = []

        # Teamspaces (newer workspaces keep top-level pages under teams).
        team_ids = [t for t, team in self.store.all("team").items() if team.get("space_id") == sid]
        for tid in team_ids:
            team = self.store.get("team", tid) or {}
            if team.get("pages"):
                result.append(TreeNode(id=tid, title=team.get("name") or "Teamspace",
                                       kind="teamspace", icon=_icon(team.get("icon")), space_id=sid))

        page_ids: list[str] = list(space.get("pages") or [])
        for view in self.store.all("space_view").values():
            if view.get("space_id") == sid:
                page_ids += view.get("private_pages") or []
                page_ids += view.get("bookmarked_pages") or []

        # Pages shared with this user - this is what a guest sees in the sidebar.
        try:
            shared = self._post("getUserSharedPagesInSpace", {"spaceId": sid, "includeDeleted": False})
            # Returned as plain ids (current API) or as {"id": ...} objects (older responses).
            page_ids += [p if isinstance(p, str) else p.get("id", "")
                         for p in shared.get("pages") or [] if isinstance(p, (str, dict))]
        except AuthError:
            raise
        except NotionError:
            pass

        result += self._nodes_for(page_ids, sid)
        return result

    def _nodes_for(self, ids: list[str], space_id: str) -> list[TreeNode]:
        """Tree nodes for the pages and databases among ``ids``; other blocks are ignored."""
        ids = [i for i in dict.fromkeys(ids) if i]
        self.sync_records("block", ids, space_id)
        self._load_users([b for b in map(self.store.block, ids) if b])
        nodes = []
        for bid in ids:
            block = self.store.block(bid)
            if not block or block.get("alive") is False:
                continue
            btype = block.get("type")
            if btype in PAGE_TYPES:
                nodes.append(TreeNode(id=bid, title=self.block_title(block) or "Untitled",
                                      kind="page", icon=_icon((block.get("format") or {}).get("page_icon")),
                                      space_id=block.get("space_id") or space_id,
                                      last_edited_by=self._person(block, "last_edited_by_id")))
            elif btype in DATABASE_TYPES:
                nodes.append(TreeNode(id=bid, title=self.block_title(block) or "Untitled database",
                                      kind="database", space_id=block.get("space_id") or space_id,
                                      icon=_icon((block.get("format") or {}).get("page_icon")),
                                      has_children=False,
                                      last_edited_by=self._person(block, "last_edited_by_id")))
        return nodes

    def space_name(self, space_id: str) -> str:
        try:
            self.sync_records("space", [space_id], space_id)
        except NotionError:
            pass
        name = (self.store.get("space", space_id) or {}).get("name", "")
        if not name:  # e.g. a workspace you are a guest in
            name = self.public_space_info([space_id]).get(space_id, {}).get("name", "")
        return name

    # ---------------------------------------------------------------- feeds
    def block_title(self, block: dict) -> str:
        if block.get("type") in DATABASE_TYPES:
            coll = self._collection_for(block)
            if coll:
                return plain_text(self.rich_text(coll.get("name")))
        return plain_text(self.rich_text((block.get("properties") or {}).get("title")))

    def _collection_id(self, block: dict) -> str:
        pointer = (block.get("format") or {}).get("collection_pointer") or {}
        return block.get("collection_id") or pointer.get("id") or ""

    def _collection_for(self, block: dict) -> Optional[dict]:
        """The collection (database) behind a database block, fetched if needed.

        Linked databases, and some databases shared with guests, name their collection only on
        their view. Without this the title stayed "Untitled" until loading some other page
        happened to bring the records in.
        """
        space_id = block.get("space_id", "")
        cid = self._collection_id(block)
        if not cid:
            cid, space_id = self._collection_from_view(block, space_id)
        if cid and self.store.get("collection", cid) is None:
            pointer = (block.get("format") or {}).get("collection_pointer") or {}
            try:
                self.sync_records("collection", [cid], pointer.get("spaceId") or space_id)
            except AuthError:
                raise
            except NotionError:
                pass
        if not cid or self.store.get("collection", cid) is None:
            # Last resort, as the Notion web app does: the database's own page chunk carries its
            # collection and views.
            self._load_first_chunk(block)
            cid = cid or self._collection_from_view(block, space_id)[0]
        return self.store.get("collection", cid) if cid else None

    def _collection_from_view(self, block: dict, space_id: str) -> tuple[str, str]:
        view_ids = block.get("view_ids") or []
        if not view_ids:
            return "", space_id
        try:
            self.sync_records("collection_view", view_ids[:1], space_id)
        except AuthError:
            raise
        except NotionError:
            pass
        view = self.store.get("collection_view", view_ids[0]) or {}
        pointer = (view.get("format") or {}).get("collection_pointer") or {}
        return pointer.get("id") or view.get("collection_id") or "", pointer.get("spaceId") or space_id

    def _load_first_chunk(self, block: dict) -> None:
        for page_id in dict.fromkeys(filter(None, (block.get("id"), block.get("parent_id")))):
            try:
                self._post("loadPageChunk", {"pageId": page_id, "limit": 50, "cursor": {"stack": []},
                                             "chunkNumber": 0, "verticalColumns": False})
            except AuthError:
                raise
            except NotionError:
                continue
            return

    def load_feed(self, target_id: str) -> Feed:
        feed = self._load_feed(to_uuid(target_id))
        feed.kind = feed.kind or "page"
        # Workspace the page lives in, for the Recent list.
        block = self.store.block(to_uuid(target_id)) or {}
        feed.workspace_id = block.get("space_id", "")
        if feed.workspace_id:
            feed.workspace = self.space_name(feed.workspace_id)
        return feed

    def _load_feed(self, target_id: str) -> Feed:
        block = self.get_block(target_id)
        if not block:
            raise NotionError(
                "Page not found, or your account has no access to it. "
                "Check that you are signed in with the account the page was shared with."
            )
        btype = block.get("type")
        if btype in DATABASE_TYPES:
            return self._feed_from_database(block)

        self.load_page_chunks(target_id)
        self.sync_records("block", block.get("content") or [], block.get("space_id", ""))
        children = [self.store.block(c) for c in block.get("content") or []]
        children = [c for c in children if c and c.get("alive", True)]

        inline_dbs = [c for c in children if c.get("type") in DATABASE_TYPES]
        if inline_dbs:
            feed = self._feed_from_database(inline_dbs[0])
            feed.title = feed.title or self.block_title(block)
            return feed

        title = self.block_title(block) or "Untitled"
        sub_pages = [c for c in children if c.get("type") in PAGE_TYPES]
        feed = Feed(id=target_id, title=title, url=page_url(target_id))
        if sub_pages:
            feed.entries = [self._entry_from_page(p) for p in sub_pages]
        else:
            feed.entries = [self._entry_from_page(block)]
        return feed

    def _entry_from_page(self, block: dict) -> Entry:
        return Entry(
            id=block["id"],
            title=self.block_title(block) or "Untitled",
            url=page_url(block["id"]),
            created_time=from_millis(block.get("created_time")),
            last_edited_time=from_millis(block.get("last_edited_time")),
            created_by=self._person(block, "created_by_id"),
            last_edited_by=self._person(block, "last_edited_by_id"),
        )

    def _feed_from_database(self, block: dict, limit: int = 5000) -> Feed:
        collection = self._collection_for(block)
        if not collection:
            raise NotionError("Could not load the database behind this page (no access?).")
        cid = collection["id"]
        space_id = collection.get("space_id") or block.get("space_id", "")
        view_ids = block.get("view_ids") or []
        self.sync_records("collection_view", view_ids[:1], space_id)
        view = self.store.get("collection_view", view_ids[0]) if view_ids else None

        row_ids = self._query_collection(cid, view_ids[0] if view_ids else "", space_id, limit)
        self.sync_records("block", row_ids, space_id)
        rows = [b for b in map(self.store.block, row_ids) if b]
        self._load_users(rows)
        self._load_linked_pages(rows, space_id)

        schema: dict = collection.get("schema") or {}
        ordered = self._ordered_property_ids(schema, view)
        names = [schema[pid].get("name", pid) for pid in ordered]
        types = {schema[pid].get("name", pid): schema[pid].get("type", "") for pid in ordered}
        options = {schema[pid].get("name", pid): [o.get("value", "") for o in schema[pid].get("options") or []
                                                   if isinstance(o, dict) and o.get("value")]
                   for pid in ordered if schema[pid].get("options")}

        feed = Feed(
            id=block["id"],
            title=plain_text(self.rich_text(collection.get("name"))) or "Untitled database",
            url=page_url(block["id"]),
            property_names=names,
            property_types=types,
            property_options=options,
            kind="database",
        )
        for rid in row_ids:
            row = self.store.block(rid)
            if not row or row.get("alive") is False:
                continue
            entry = self._entry_from_page(row)
            props = row.get("properties") or {}
            for pid in ordered:
                spec = schema[pid]
                name = spec.get("name", pid)
                entry.properties[name] = self.property_value(spec, props.get(pid), row)
                if spec.get("type") == "text" and props.get(pid):
                    entry.rich_properties[name] = self.rich_text(props.get(pid))
            entry.property_types = types
            feed.entries.append(entry)
        return feed

    @staticmethod
    def _ordered_property_ids(schema: dict, view: Optional[dict]) -> list[str]:
        ids: list[str] = []
        fmt = (view or {}).get("format") or {}
        for key, value in fmt.items():
            if key.endswith("_properties") and isinstance(value, list):
                ids = [p.get("property") for p in value if isinstance(p, dict) and p.get("property") in schema]
                break
        ids += [pid for pid in schema if pid not in ids]
        return [pid for pid in ids if pid != "title"]

    def _query_collection(self, collection_id: str, view_id: str, space_id: str, limit: int) -> list[str]:
        payload = {
            "collection": {"id": collection_id, "spaceId": space_id},
            "collectionView": {"id": view_id, "spaceId": space_id},
            "loader": {
                "type": "reducer",
                "reducers": {"collection_group_results": {"type": "results", "limit": limit}},
                "searchQuery": "",
                "userTimeZone": "Europe/London",
            },
        }
        try:
            data = self._post("queryCollection", payload)
            result = (data.get("result") or {})
            ids = ((result.get("reducerResults") or {}).get("collection_group_results") or {}).get("blockIds")
            if ids is not None:
                return list(ids)
        except AuthError:
            raise
        except NotionError:
            pass
        # Older loader shape.
        data = self._post("queryCollection", {
            "collectionId": collection_id,
            "collectionViewId": view_id,
            "query": {},
            "loader": {"type": "table", "limit": limit, "searchQuery": "",
                       "userTimeZone": "Europe/London", "loadContentCover": False},
        })
        return list((data.get("result") or {}).get("blockIds") or [])

    # ----------------------------------------------------------- properties
    def property_value(self, spec: dict, value: Any, row: dict) -> str:
        ptype = spec.get("type", "")
        if ptype == "created_time":
            dt = from_millis(row.get("created_time"))
            return dt.strftime("%Y-%m-%d %H:%M") if dt else ""
        if ptype == "last_edited_time":
            dt = from_millis(row.get("last_edited_time"))
            return dt.strftime("%Y-%m-%d %H:%M") if dt else ""
        if ptype == "created_by":
            return self.user_name(row.get("created_by_id", "")) if row.get("created_by_id") else ""
        if ptype == "last_edited_by":
            return self.user_name(row.get("last_edited_by_id", "")) if row.get("last_edited_by_id") else ""
        if not value:
            return ""
        if ptype == "checkbox":
            return "Yes" if plain_text(self.rich_text(value)).strip().lower() == "yes" else "No"
        if ptype == "file":
            return ", ".join(s[0] for s in value if isinstance(s, list) and s and s[0] != ",")
        if ptype in ("person", "relation"):
            parts = [p.text for p in self.rich_text(value) if p.text.strip(", ")]
            return ", ".join(parts)
        return plain_text(self.rich_text(value)).strip()

    # ------------------------------------------------------------ rich text
    @staticmethod
    def _page_links(value: Any) -> list[tuple[str, str]]:
        """(page id, workspace id) of every page a text value links to: page mentions, relations."""
        links = []
        for seg in value if isinstance(value, list) else []:
            if isinstance(seg, list) and len(seg) > 1 and isinstance(seg[1], list):
                for deco in seg[1]:
                    if isinstance(deco, list) and len(deco) > 1 and deco[0] == "p" and isinstance(deco[1], str):
                        links.append((deco[1], deco[2] if len(deco) > 2 and isinstance(deco[2], str) else ""))
        return links

    def _load_linked_pages(self, rows: list[dict], space_id: str = "") -> None:
        """Fetch, in one go, the pages that the rows' fields link to, so their titles show.

        Relations and page mentions only hold the other page's id; without its record the title
        would read "Untitled page" until that page happened to be opened.
        """
        by_space: dict[str, list[str]] = {}
        for row in rows:
            for value in (row.get("properties") or {}).values():
                for pid, sid in self._page_links(value):
                    if self.store.block(pid) is None and pid not in self._unreadable:
                        by_space.setdefault(sid or row.get("space_id") or space_id, []).append(pid)
        for sid, ids in by_space.items():
            self._fetch_pages(ids, sid)

    def _fetch_pages(self, ids: list[str], space_id: str) -> None:
        try:
            self.sync_records("block", ids, space_id)
        except AuthError:
            raise
        except NotionError:
            return  # e.g. offline: try again next time
        self._unreadable.update(i for i in ids if self.store.block(i) is None)

    def _linked_title(self, page_id: str, space_id: str = "") -> str:
        target = self.store.block(page_id)
        if target is None and page_id not in self._unreadable:
            self._fetch_pages([page_id], space_id or self._space_of(page_id))
            target = self.store.block(page_id)
        if target is None:
            return "Linked page"  # not shared with this account
        return self.block_title(target) or "Untitled"

    def rich_text(self, value: Any) -> list[RichText]:
        """Convert Notion's decorated-text arrays to RichText runs."""
        out: list[RichText] = []
        if not isinstance(value, list):
            return out
        for seg in value:
            if not isinstance(seg, list) or not seg:
                continue
            text = seg[0] if isinstance(seg[0], str) else ""
            decorations = seg[1] if len(seg) > 1 and isinstance(seg[1], list) else []
            run = RichText(text=text)
            for deco in decorations:
                if not isinstance(deco, list) or not deco:
                    continue
                code = deco[0]
                arg = deco[1] if len(deco) > 1 else None
                if code == "b":
                    run.bold = True
                elif code == "i":
                    run.italic = True
                elif code == "s":
                    run.strike = True
                elif code == "_":
                    run.underline = True
                elif code == "c":
                    run.code = True
                elif code == "a" and isinstance(arg, str):
                    run.href = arg if arg.startswith(("http", "mailto:")) else "https://www.notion.so" + arg
                elif code == "p" and isinstance(arg, str):
                    space = deco[2] if len(deco) > 2 and isinstance(deco[2], str) else ""
                    run.text = self._linked_title(arg, space)
                    run.href = page_url(arg)
                elif code == "u" and isinstance(arg, str):
                    run.text = "@" + self.user_name(arg)
                elif code == "d" and isinstance(arg, dict):
                    run.text = format_date(arg)
                elif code == "e" and isinstance(arg, str):
                    run.text = arg
                    run.code = True
                elif code == "lm" and isinstance(arg, dict):
                    run.href = arg.get("href")
                    run.text = arg.get("title") or arg.get("href") or run.text
            out.append(run)
        return out

    # --------------------------------------------------------------- blocks
    def load_body(self, entry: Entry) -> list[Block]:
        self.load_page_chunks(entry.id)
        if self.store.block(entry.id) is None:
            self.get_block(entry.id)
        self._ensure_tree(entry.id)
        root = self.store.block(entry.id) or {}
        return self.convert_children(root)

    def convert_children(self, block: dict, depth: int = 0) -> list[Block]:
        out: list[Block] = []
        if depth > 20:
            return out
        for cid in block.get("content") or []:
            child = self.store.block(cid)
            if not child or child.get("alive") is False:
                continue
            out.extend(self.convert_block(child, depth + 1))
        return out

    def convert_block(self, b: dict, depth: int = 0) -> list[Block]:
        btype = b.get("type", "")
        props = b.get("properties") or {}
        fmt = b.get("format") or {}
        title = self.rich_text(props.get("title"))

        if btype in _SKIP_TYPES:
            return []
        if btype in _FLATTEN_TYPES:
            return self.convert_children(b, depth)
        if btype == "transclusion_reference":
            ref = self.store.block((fmt.get("transclusion_reference_pointer") or {}).get("id", ""))
            return self.convert_children(ref, depth) if ref else []
        if btype in PAGE_TYPES:
            return [Block(type="child_page", rich_text=[RichText(self.block_title(b) or "Untitled")],
                          url=page_url(b["id"]))]
        if btype == "alias":
            target_id = (fmt.get("alias_pointer") or {}).get("id", "")
            target = self.store.block(target_id) if target_id else None
            name = self.block_title(target) if target else "Linked page"
            return [Block(type="child_page", rich_text=[RichText(name)], url=page_url(target_id) if target_id else "")]
        if btype in DATABASE_TYPES:
            return [Block(type="child_database", rich_text=[RichText(self.block_title(b) or "Database")],
                          url=page_url(b["id"]))]
        if btype == "table":
            return [self._convert_table(b)]

        mapped = _BLOCK_TYPE_MAP.get(btype)
        if mapped:
            block = Block(type=mapped, rich_text=title)
            if mapped == "to_do":
                block.checked = plain_text(self.rich_text(props.get("checked"))).lower() == "yes"
            elif mapped == "code":
                block.language = plain_text(self.rich_text(props.get("language")))
            elif mapped == "callout":
                block.icon = _icon(fmt.get("page_icon"))
            elif mapped == "image":
                block.url = self.file_url(b)
                block.caption = self.rich_text(props.get("caption"))
                block.rich_text = []
            elif mapped == "bookmark":
                block.url = plain_text(self.rich_text(props.get("link")))
                block.caption = title or self.rich_text(props.get("description"))
                block.rich_text = []
            if mapped not in ("image", "bookmark", "code", "equation", "divider"):
                block.children = self.convert_children(b, depth)
            return [block]
        if btype in _FILE_TYPES:
            return [Block(type="file", url=self.file_url(b), caption=self.rich_text(props.get("caption")) or title)]
        if btype in _EMBED_TYPES:
            url = fmt.get("display_source") or plain_text(self.rich_text(props.get("source")))
            return [Block(type="embed", url=url, caption=self.rich_text(props.get("caption")))]
        # Unknown block type: keep any text and children rather than losing content.
        if title or b.get("content"):
            return [Block(type="paragraph", rich_text=title, children=self.convert_children(b, depth))]
        return []

    def _convert_table(self, b: dict) -> Block:
        fmt = b.get("format") or {}
        columns = fmt.get("table_block_column_order") or []
        table = Block(type="table", has_header_row=bool(fmt.get("table_block_column_header")))
        for rid in b.get("content") or []:
            row = self.store.block(rid)
            if not row:
                continue
            cells = (row.get("properties") or {})
            cols = columns or list(cells.keys())
            table.rows.append([self.rich_text(cells.get(c)) for c in cols])
        return table

    def fetch_image(self, url: str) -> bytes:
        """Download a picture shown in a note. Notion's /image/ address is fetched with the sign-in (on
        the host in use); anything else without it, so the session never goes to another site."""
        from urllib.parse import urlparse
        from notion_feed_reader import images
        parts = urlparse(url)
        if images.is_notion_host(url) and parts.path.startswith("/image/"):
            local = f"{self.host}{parts.path}" + (f"?{parts.query}" if parts.query else "")
            return images.download(local, session=self.session)
        return images.download(url)

    def file_url(self, b: dict) -> str:
        src = (b.get("format") or {}).get("display_source") or plain_text(
            self.rich_text((b.get("properties") or {}).get("source"))
        )
        if not src:
            return ""
        if src.startswith("attachment:") or "amazonaws.com" in src or "notion-static" in src:
            # Notion-hosted files need a signed URL; this proxy URL works for
            # anyone signed in to Notion with access to the page.
            return (f"https://www.notion.so/image/{quote(src, safe='')}"
                    f"?table=block&id={b.get('id', '')}&cache=v2")
        return src


def _icon(icon: Any) -> str:
    """Emoji icons are returned as-is; image icons are dropped."""
    if isinstance(icon, str) and icon and not icon.startswith(("http", "/", "attachment:")) and len(icon) <= 8:
        return icon
    return ""


def format_date(d: dict) -> str:
    def part(date_key: str, time_key: str) -> str:
        date = d.get(date_key) or ""
        tm = d.get(time_key) or ""
        return f"{date} {tm}".strip()

    start = part("start_date", "start_time")
    end = part("end_date", "end_time")
    return f"{start} → {end}" if end else start
