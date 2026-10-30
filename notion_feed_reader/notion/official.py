"""Client for the official Notion API (https://api.notion.com/v1).

Used when the workspace owner provides an internal integration token
and shares the pages with that integration. This is the
supported, stable route, but it only sees pages explicitly shared with the
integration.
"""
from __future__ import annotations

import time
from typing import Any, Optional

import requests

from notion_feed_reader.models import Block, Entry, Feed, RichText, TreeNode, plain_text
from notion_feed_reader.notion import AuthError, NetworkError, NotionError
from notion_feed_reader.notion.ids import from_iso, page_url, to_uuid
from notion_feed_reader.notion.official_write import OfficialWriter

API_URL = "https://api.notion.com/v1/"
NOTION_VERSION = "2022-06-28"

_SIMPLE_TEXT_BLOCKS = {
    "paragraph", "heading_1", "heading_2", "heading_3", "bulleted_list_item",
    "numbered_list_item", "to_do", "toggle", "quote", "callout", "code",
}
_FILE_BLOCKS = {"video", "file", "pdf", "audio"}


class OfficialNotionClient(OfficialWriter):
    def __init__(self, token: str, timeout: float = 30.0) -> None:
        if not token:
            raise AuthError("No integration token supplied.")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {token}",
            "Notion-Version": NOTION_VERSION,
            "Content-Type": "application/json",
        })
        self._users: dict[str, str] = {}
        self._titles: dict[str, str] = {}
        self._workspace_name = "Integration workspace"
        self._avatar_url = ""

    # ------------------------------------------------------------------ HTTP
    def fetch_image(self, url: str) -> bytes:
        """Download a picture shown in a note (signed file links need no token, so none is sent)."""
        from notion_feed_reader import images
        return images.download(url)

    def _request(self, method: str, path: str, *, json: Optional[dict] = None,
                 params: Optional[dict] = None, retries: int = 4) -> dict:
        delay = 1.0
        for attempt in range(retries + 1):
            try:
                resp = self.session.request(method, API_URL + path, json=json, params=params,
                                            timeout=self.timeout)
            except requests.RequestException as exc:
                # No connection at all: one retry is enough (offline, saved copies take over quickly).
                if attempt == retries or (isinstance(exc, requests.ConnectionError) and attempt >= 1):
                    raise NetworkError(f"Network error calling {path}: {exc}") from exc
                time.sleep(delay)
                delay *= 2
                continue
            if resp.status_code == 401:
                raise AuthError("The integration token was rejected by Notion.")
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                retry_after = resp.headers.get("Retry-After")
                time.sleep(float(retry_after) if retry_after and retry_after.isdigit() else delay)
                delay *= 2
                continue
            if resp.status_code >= 400:
                try:
                    msg = resp.json().get("message", resp.text[:300])
                except ValueError:
                    msg = resp.text[:300]
                raise NotionError(f"{method} {path} failed ({resp.status_code}): {msg}")
            return resp.json()
        raise NotionError(f"{path} failed after retries")

    def _paginate(self, method: str, path: str, body: Optional[dict] = None) -> list[dict]:
        results: list[dict] = []
        cursor = None
        while True:
            if method == "GET":
                params = {"page_size": 100}
                if cursor:
                    params["start_cursor"] = cursor
                data = self._request("GET", path, params=params)
            else:
                payload = dict(body or {}, page_size=100)
                if cursor:
                    payload["start_cursor"] = cursor
                data = self._request("POST", path, json=payload)
            results += data.get("results") or []
            if not data.get("has_more"):
                return results
            cursor = data.get("next_cursor")

    # ------------------------------------------------------------ identity
    def whoami(self) -> str:
        me = self._request("GET", "users/me")
        bot = me.get("bot") or {}
        self._workspace_name = bot.get("workspace_name") or self._workspace_name
        owner = (bot.get("owner") or {}).get("user") or {}  # the person, when the integration is theirs
        self._avatar_url = owner.get("avatar_url") or ""
        return f"{me.get('name') or 'Integration'} ({self._workspace_name})"

    def profile_photo(self) -> str:
        """The address of the integration owner's profile photo ("" when Notion gives none)."""
        return self._avatar_url

    # ----------------------------------------------------------- workspace
    def list_workspaces(self) -> list[TreeNode]:
        return [TreeNode(id="integration", title=self._workspace_name, kind="workspace")]

    def list_children(self, node: TreeNode) -> list[TreeNode]:
        if node.kind == "workspace":
            items = self._paginate("POST", "search", {})
            ids = {i["id"] for i in items}
            nodes = []
            for item in items:
                parent = item.get("parent") or {}
                parent_id = parent.get("page_id") or parent.get("database_id") or parent.get("block_id")
                # Show only the top of what the integration can see.
                if parent_id in ids or item.get("archived"):
                    continue
                nodes.append(self._node(item))
            return nodes
        if node.kind == "page":
            nodes = []
            for child in self._paginate("GET", f"blocks/{node.id}/children"):
                if child["type"] == "child_page":
                    nodes.append(TreeNode(id=child["id"], title=child["child_page"].get("title") or "Untitled",
                                          kind="page", last_edited_by=self._person(child, "last_edited_by")))
                elif child["type"] == "child_database":
                    nodes.append(TreeNode(id=child["id"], title=child["child_database"].get("title") or "Database",
                                          kind="database", has_children=False,
                                          last_edited_by=self._person(child, "last_edited_by")))
            return nodes
        return []

    def _node(self, item: dict) -> TreeNode:
        is_db = item.get("object") == "database"
        title = plain_text(self.rich_text(item.get("title"))) if is_db else self._page_title(item)
        icon = (item.get("icon") or {}).get("emoji", "")
        return TreeNode(id=item["id"], title=title or "Untitled", kind="database" if is_db else "page",
                        icon=icon, has_children=not is_db, last_edited_by=self._person(item, "last_edited_by"))

    # ---------------------------------------------------------------- feeds
    def load_feed(self, target_id: str) -> Feed:
        feed = self._load_feed(to_uuid(target_id))
        feed.kind = feed.kind or "page"
        feed.workspace, feed.workspace_id = self._workspace_name, "integration"
        return feed

    def _load_feed(self, target_id: str) -> Feed:
        try:
            db = self._request("GET", f"databases/{target_id}")
        except AuthError:
            raise
        except NotionError:
            db = None
        if db:
            return self._feed_from_database(db)

        try:
            page = self._request("GET", f"pages/{target_id}")
        except NotionError as exc:
            raise NotionError(
                "Page not found. Make sure the page is shared with the integration "
                "(••• menu → Connections)."
            ) from exc
        children = self._paginate("GET", f"blocks/{target_id}/children")
        inline = [c for c in children if c["type"] == "child_database"]
        if inline:
            db = self._request("GET", f"databases/{inline[0]['id']}")
            return self._feed_from_database(db)
        title = self._page_title(page)
        feed = Feed(id=target_id, title=title, url=page.get("url") or page_url(target_id))
        sub_pages = [c for c in children if c["type"] == "child_page"]
        if sub_pages:
            for c in sub_pages:
                feed.entries.append(Entry(
                    id=c["id"], title=c["child_page"].get("title") or "Untitled", url=page_url(c["id"]),
                    created_time=from_iso(c.get("created_time")),
                    last_edited_time=from_iso(c.get("last_edited_time")),
                    created_by=self._person(c, "created_by"),
                    last_edited_by=self._person(c, "last_edited_by"),
                ))
        else:
            feed.entries.append(self._entry_from_page(page, {}))
        return feed

    def _feed_from_database(self, db: dict) -> Feed:
        schema: dict = db.get("properties") or {}
        names = [n for n, spec in schema.items() if spec.get("type") != "title"]
        types = {n: schema[n].get("type", "") for n in names}
        options = {n: [o.get("name", "") for o in (schema[n].get(types[n]) or {}).get("options") or []
                       if isinstance(o, dict) and o.get("name")]
                   for n in names if types[n] in ("select", "status", "multi_select")}
        feed = Feed(
            id=db["id"],
            title=plain_text(self.rich_text(db.get("title"))) or "Untitled database",
            url=db.get("url") or page_url(db["id"]),
            property_names=names,
            property_types=types,
            property_options=options,
            kind="database",
        )
        for page in self._paginate("POST", f"databases/{db['id']}/query", {}):
            if page.get("archived") or page.get("in_trash"):
                continue
            feed.entries.append(self._entry_from_page(page, types))
        return feed

    def _entry_from_page(self, page: dict, types: dict[str, str]) -> Entry:
        entry = Entry(
            id=page["id"],
            title=self._page_title(page) or "Untitled",
            url=page.get("url") or page_url(page["id"]),
            created_time=from_iso(page.get("created_time")),
            last_edited_time=from_iso(page.get("last_edited_time")),
            created_by=self._person(page, "created_by"),
            last_edited_by=self._person(page, "last_edited_by"),
            property_types=types,
        )
        for name, prop in (page.get("properties") or {}).items():
            if prop.get("type") != "title":
                entry.properties[name] = self.property_value(prop)
                if prop.get("type") == "rich_text" and prop.get("rich_text"):
                    entry.rich_properties[name] = self.rich_text(prop.get("rich_text"))
        return entry

    def _page_title(self, page: dict) -> str:
        for prop in (page.get("properties") or {}).values():
            if prop.get("type") == "title":
                return plain_text(self.rich_text(prop.get("title")))
        return ""

    # ----------------------------------------------------------- properties
    def property_value(self, prop: dict) -> str:
        ptype = prop.get("type", "")
        value = prop.get(ptype)
        if value is None:
            return ""
        if ptype in ("rich_text", "title"):
            return plain_text(self.rich_text(value))
        if ptype in ("select", "status"):
            return value.get("name", "")
        if ptype == "multi_select":
            return ", ".join(v.get("name", "") for v in value)
        if ptype == "date":
            return _date(value)
        if ptype in ("people",):
            return ", ".join(self._user(u) for u in value)
        if ptype in ("created_by", "last_edited_by"):
            return self._user(value)
        if ptype in ("created_time", "last_edited_time"):
            dt = from_iso(value)
            return dt.strftime("%Y-%m-%d %H:%M") if dt else ""
        if ptype == "checkbox":
            return "Yes" if value else "No"
        if ptype == "files":
            return ", ".join(f.get("name", "") for f in value)
        if ptype == "relation":
            return ", ".join(self._title_of(r.get("id", "")) for r in value)
        if ptype == "formula":
            return _scalar(value)
        if ptype == "rollup":
            if value.get("type") == "array":
                return ", ".join(self.property_value(v) for v in value.get("array") or [])
            return _scalar(value)
        if ptype == "unique_id":
            prefix = value.get("prefix")
            return f"{prefix}-{value.get('number')}" if prefix else str(value.get("number", ""))
        if ptype == "verification":
            return value.get("state", "")
        if isinstance(value, (str, int, float)):
            return str(value)
        return ""

    def _user(self, user: dict) -> str:
        uid = user.get("id", "")
        if user.get("name"):
            return user["name"]
        if uid not in self._users:
            try:
                self._users[uid] = self._request("GET", f"users/{uid}").get("name") or uid
            except NotionError:
                self._users[uid] = uid
        return self._users[uid]

    def _person(self, obj: dict, key: str) -> str:
        """A page's creator or last editor by name; "" when the integration may not read people."""
        user = obj.get(key) or {}
        if not user.get("id"):
            return ""
        name = self._user(user)
        return "" if name == user.get("id") else name

    def _title_of(self, page_id: str) -> str:
        if page_id not in self._titles:
            try:
                self._titles[page_id] = self._page_title(self._request("GET", f"pages/{page_id}")) or page_id
            except NotionError:
                self._titles[page_id] = page_id
        return self._titles[page_id]

    # ------------------------------------------------------------ rich text
    @staticmethod
    def rich_text(items: Any) -> list[RichText]:
        out = []
        for item in items or []:
            ann = item.get("annotations") or {}
            text = item.get("plain_text", "")
            if item.get("type") == "equation":
                ann = dict(ann, code=True)
            out.append(RichText(
                text=text, bold=ann.get("bold", False), italic=ann.get("italic", False),
                strike=ann.get("strikethrough", False), underline=ann.get("underline", False),
                code=ann.get("code", False), href=item.get("href"),
            ))
        return out

    # --------------------------------------------------------------- blocks
    def load_body(self, entry: Entry) -> list[Block]:
        return self._children(entry.id, 0)

    def _children(self, block_id: str, depth: int) -> list[Block]:
        if depth > 20:
            return []
        out: list[Block] = []
        for raw in self._paginate("GET", f"blocks/{block_id}/children"):
            out.extend(self._convert(raw, depth))
        return out

    def _convert(self, raw: dict, depth: int) -> list[Block]:
        btype = raw.get("type", "")
        data = raw.get(btype) or {}
        nested = (lambda: self._children(raw["id"], depth + 1)) if raw.get("has_children") else (lambda: [])

        if btype in ("column_list", "column", "synced_block"):
            return nested()
        if btype in _SIMPLE_TEXT_BLOCKS:
            block = Block(type=btype, rich_text=self.rich_text(data.get("rich_text")))
            block.checked = bool(data.get("checked"))
            block.language = data.get("language", "") if btype == "code" else ""
            if btype == "callout":
                block.icon = (data.get("icon") or {}).get("emoji", "")
            if btype != "code":
                block.children = nested()
            return [block]
        if btype == "divider":
            return [Block(type="divider")]
        if btype == "equation":
            return [Block(type="equation", rich_text=[RichText(data.get("expression", ""))])]
        if btype == "image" or btype in _FILE_BLOCKS:
            url = (data.get("external") or {}).get("url") or (data.get("file") or {}).get("url", "")
            return [Block(type="image" if btype == "image" else "file", url=url,
                          caption=self.rich_text(data.get("caption")))]
        if btype in ("bookmark", "embed", "link_preview"):
            return [Block(type="bookmark" if btype == "bookmark" else "embed", url=data.get("url", ""),
                          caption=self.rich_text(data.get("caption")))]
        if btype == "child_page":
            return [Block(type="child_page", rich_text=[RichText(data.get("title") or "Untitled")],
                          url=page_url(raw["id"]))]
        if btype == "child_database":
            return [Block(type="child_database", rich_text=[RichText(data.get("title") or "Database")],
                          url=page_url(raw["id"]))]
        if btype == "link_to_page":
            target = data.get("page_id") or data.get("database_id") or ""
            return [Block(type="child_page", rich_text=[RichText(self._title_of(target) if target else "Linked page")],
                          url=page_url(target) if target else "")]
        if btype == "table":
            table = Block(type="table", has_header_row=bool(data.get("has_column_header")))
            for row in self._paginate("GET", f"blocks/{raw['id']}/children"):
                cells = (row.get("table_row") or {}).get("cells") or []
                table.rows.append([self.rich_text(c) for c in cells])
            return [table]
        return []


def _date(value: dict) -> str:
    start = (value.get("start") or "").replace("T", " ")[:16]
    end = (value.get("end") or "").replace("T", " ")[:16]
    return f"{start} → {end}" if end else start


def _scalar(value: dict) -> str:
    vtype = value.get("type", "")
    inner = value.get(vtype)
    if inner is None:
        return ""
    if vtype == "date":
        return _date(inner)
    if vtype == "boolean":
        return "Yes" if inner else "No"
    return str(inner)
