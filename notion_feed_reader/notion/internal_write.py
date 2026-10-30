"""Creating and editing notes through Notion's web API (the client used after "Sign in with Notion").

Notion's web app writes with "transactions": lists of operations on records (set a record, update
some of its keys, add a block to its parent's content list...), sent to ``saveTransactionsFanout``.
A new note in a database is a page whose parent is the database's collection; its page content is a
list of child blocks.

Notion rejects a plain ``set`` of a block property other than the title ("Block property value
updates must use high-level property operations"), so fields and block properties are written with
``updateBlockPropertyValue``, which wraps the ``set`` as its ``primitiveOp``. Titles keep the plain
``set``, which Notion still accepts.
"""
from __future__ import annotations

import re
import time
import uuid
from typing import TYPE_CHECKING, Optional
from urllib.parse import parse_qs, unquote, urlparse

import requests

from notion_feed_reader import images

from notion_feed_reader.models import Block, Entry, Feed, RichText
from notion_feed_reader.notes import (NoteDraft, NoteError, Permission, bulk_value, field_kind, unsupported_blocks,
                                      validate)
from notion_feed_reader.notion import AuthError, NotionError
from notion_feed_reader.notion.ids import to_uuid

if TYPE_CHECKING:  # pragma: no cover
    from notion_feed_reader.notion.internal import InternalNotionClient

WRITE_ROLES = {"editor", "read_and_write"}
ROLE_WORDS = {"comment_only": "can comment", "reader": "can view", "none": "no access"}

# Our block types -> Notion web block types (the reverse of the reader's mapping).
_WRITE_TYPES = {
    "paragraph": "text", "heading_1": "header", "heading_2": "sub_header", "heading_3": "sub_sub_header",
    "bulleted_list_item": "bulleted_list", "numbered_list_item": "numbered_list", "to_do": "to_do",
    "toggle": "toggle", "quote": "quote", "callout": "callout", "code": "code", "divider": "divider",
    "image": "image", "bookmark": "bookmark", "equation": "equation", "table": "table",
}


def decorated(parts: list[RichText]) -> list:
    """RichText runs -> Notion's decorated-text arrays ([["text", [["b"], ["a", url]]], ...])."""
    out = []
    for p in parts:
        if not p.text:
            continue
        decos = [[code] for code, on in (("b", p.bold), ("i", p.italic), ("s", p.strike), ("_", p.underline),
                                          ("c", p.code)) if on]
        if p.href:
            decos.append(["a", p.href])
        out.append([p.text, decos] if decos else [p.text])
    return out


def _file_ids(source: str) -> list[str]:
    """The Notion file id in a stored file's address (attachment:<id>:name, or .../<space>/<id>/name)."""
    m = re.match(r"attachment:([0-9a-f-]{36})", source) or re.search(r"/[0-9a-f-]{36}/([0-9a-f-]{36})/", source)
    return [m.group(1)] if m else []


def _now_ms() -> int:
    return int(time.time() * 1000)


def _new_id() -> str:
    return str(uuid.uuid4())


class InternalWriter:
    """Write support, mixed into InternalNotionClient."""

    # ------------------------------------------------------------- access
    def permission(self: "InternalNotionClient", feed: Feed) -> Permission:
        """Whether this account may add and edit notes in ``feed`` (your role on its page or database)."""
        block_id = to_uuid(feed.id)
        if self.store.block(block_id) is None:
            self.get_block(block_id)
        if self.store.block(block_id) is None:
            return Permission(False, "Notion did not return this page or database to your account.")
        role = self.store.roles.get(("block", block_id), "")
        if not role:  # loaded through a page chunk: ask Notion for this record's role
            try:
                self._post("syncRecordValues", {"requests": [{"pointer": {
                    "table": "block", "id": block_id, "spaceId": self.store.block(block_id).get("space_id", "")},
                    "version": -1}]})
            except NotionError:
                pass
            role = self.store.roles.get(("block", block_id), "")
        if role in WRITE_ROLES or not role:  # no role reported: let Notion decide when saving
            return Permission(True)
        return Permission(False, f"Your access to “{feed.title}” is “{ROLE_WORDS.get(role, role)}”: notes "
                                 "can be read but not added or edited. Ask its owner for “Can edit” access.")

    # ------------------------------------------------------------- writes
    def create_note(self: "InternalNotionClient", feed: Feed, draft: NoteDraft) -> str:
        """Add a note to a database (or a sub-page to a page). Returns the new page's id."""
        draft = validate(feed, draft)
        parent = self.store.block(to_uuid(feed.id)) or self.get_block(to_uuid(feed.id))
        if not parent:
            raise NotionError("Could not find where to add the note.")
        space = parent.get("space_id", "")
        page_id, now = _new_id(), _now_ms()
        record = {"id": page_id, "version": 1, "type": "page", "alive": True, "space_id": space,
                  "created_time": now, "last_edited_time": now}
        if self.user_id:
            record.update(created_by_table="notion_user", created_by_id=self.user_id,
                          last_edited_by_table="notion_user", last_edited_by_id=self.user_id)
        fields: dict = {}
        if feed.kind == "database":
            collection = self._collection_for(parent)
            if not collection:
                raise NotionError("Could not read this database's fields, so the note cannot be added.")
            record.update(parent_id=collection["id"], parent_table="collection")
            fields = self._encode_fields(feed, collection, draft)
        else:  # a page: the note becomes a sub-page
            record.update(parent_id=parent["id"], parent_table="block")
        record["properties"] = {"title": decorated([RichText(draft.title)])}
        ops = [self._op("block", page_id, space, [], "set", record)]
        ops += [self._prop_op(page_id, space, pid, value) for pid, value in fields.items()]
        if feed.kind != "database":
            ops.append(self._op("block", parent["id"], space, ["content"], "listAfter", {"id": page_id}))
        ops += self._content_ops(page_id, space, draft.blocks())
        self._transact(space, ops)
        return page_id

    def update_note(self: "InternalNotionClient", feed: Feed, entry: Entry, draft: NoteDraft) -> str:
        """Save a changed title, fields and (when editable) page content of an existing note."""
        draft = validate(feed, draft)
        block = self.get_block(to_uuid(entry.id))
        if not block:
            raise NotionError("This note was not found (deleted, or no longer shared with you).")
        space, page_id = block.get("space_id", ""), block["id"]
        ops = [self._op("block", page_id, space, ["properties", "title"], "set",
                        decorated([RichText(draft.title)]))]
        if feed.kind == "database":
            collection = self._collection_for(self.store.block(to_uuid(feed.id)) or {})
            if collection:
                for pid, value in self._encode_fields(feed, collection, draft).items():
                    ops.append(self._prop_op(page_id, space, pid, value))
        if draft.content_editable:
            if entry.blocks is None or unsupported_blocks(entry.blocks):
                raise NoteError("This note's page content was not loaded, or has parts the editor cannot "
                                "keep; only its title and fields can be saved.")
            for child in block.get("content") or []:  # replace the page content
                ops.append(self._op("block", child, space, [], "update", {"alive": False}))
                ops.append(self._op("block", page_id, space, ["content"], "listRemove", {"id": child}))
            ops += self._content_ops(page_id, space, draft.blocks())
        ops.append(self._op("block", page_id, space, [], "update", {"last_edited_time": _now_ms()}))
        self._transact(space, ops)
        return page_id

    def delete_notes(self: "InternalNotionClient", feed: Feed, entries: list[Entry]) -> int:
        """Move notes to Notion's Trash, as deleting them in Notion does (they can be restored from there)."""
        by_space: dict[str, list[dict]] = {}
        for entry in entries:
            block = self.get_block(to_uuid(entry.id))
            if not block:
                raise NotionError(f"“{entry.title}” was not found (deleted, or no longer shared with you).")
            space = block.get("space_id", "")
            ops = by_space.setdefault(space, [])
            ops.append(self._op("block", block["id"], space, [], "update",
                                {"alive": False, "last_edited_time": _now_ms()}))
            if block.get("parent_table") == "block" and block.get("parent_id"):
                ops.append(self._op("block", block["parent_id"], space, ["content"], "listRemove",
                                    {"id": block["id"]}))
        for space, ops in by_space.items():
            self._transact(space, ops, "delete the notes")
        return len(entries)

    def set_field(self: "InternalNotionClient", feed: Feed, entries: list[Entry], name: str, value: str) -> int:
        """Set one field to the same value on several notes of a database."""
        value = bulk_value(feed, name, value)
        parent = self.store.block(to_uuid(feed.id)) or self.get_block(to_uuid(feed.id)) or {}
        collection = self._collection_for(parent)
        if not collection:
            raise NotionError("Could not read this database's fields, so the notes cannot be changed.")
        encoded = self._encode_fields(feed, collection, NoteDraft("-", {name: value}))
        if not encoded:
            raise NoteError(f"{name} cannot be changed here.")
        space, now = parent.get("space_id", ""), _now_ms()
        ops: list[dict] = []
        for entry in entries:
            page_id = to_uuid(entry.id)
            ops += [self._prop_op(page_id, space, pid, v) for pid, v in encoded.items()]
            ops.append(self._op("block", page_id, space, [], "update", {"last_edited_time": now}))
        self._transact(space, ops, "change the notes")
        return len(entries)

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _op(table: str, rid: str, space: str, path: list, command: str, args) -> dict:
        return {"pointer": {"table": table, "id": rid, "spaceId": space}, "path": path, "command": command,
                "args": args}

    @classmethod
    def _prop_op(cls, block_id: str, space: str, prop: str, value) -> dict:
        """Set one property of a block the way Notion's web app does now (a "high-level" operation)."""
        if prop == "title":
            return cls._op("block", block_id, space, ["properties", "title"], "set", value)
        return cls._op("block", block_id, space, ["properties", prop], "updateBlockPropertyValue",
                       {"primitiveOp": {"command": "set", "args": value}})

    def _transact(self: "InternalNotionClient", space: str, ops: list[dict], what: str = "save the note") -> None:
        payload = {"requestId": _new_id(), "transactions": [
            {"id": _new_id(), "spaceId": space, "debug": {"userAction": "NotionNotesReader.save"},
             "operations": ops}]}
        headers = {"x-notion-space-id": space} if space else None
        try:
            try:
                self._post("saveTransactionsFanout", payload, retries=1, headers=headers)
            except NotionError as exc:
                if "(404)" not in str(exc):
                    raise
                self._post("saveTransactions", payload, retries=1, headers=headers)  # older web API
        except AuthError:
            raise
        except NotionError as exc:
            if "(403)" in str(exc) or "(401)" in str(exc):
                raise NotionError("Notion refused the change: your access does not allow editing here.") from exc
            raise NotionError(f"Notion did not {what}. {exc}") from exc

    def _encode_fields(self, feed: Feed, collection: dict, draft: NoteDraft) -> dict:
        ids = {spec.get("name"): pid for pid, spec in (collection.get("schema") or {}).items()}
        out: dict = {}
        for name, value in draft.fields.items():
            pid, kind = ids.get(name), field_kind(feed, name)
            if not pid or not kind:
                continue
            if not value:
                out[pid] = []
            elif kind == "date":
                out[pid] = [["‣", [["d", {"type": "date", "start_date": value}]]]]
            elif kind == "choices":
                out[pid] = [[",".join(v.strip() for v in value.split(","))]]
            elif kind == "text":
                from notion_feed_reader.markdown_text import parse_inline
                out[pid] = decorated(parse_inline(value))
            else:  # choice, checkbox ("Yes"/"No"), number
                out[pid] = [[value]]
        return out

    def _image_source(self: "InternalNotionClient", block_id: str, space: str, url: str) -> tuple[str, list]:
        """What an image block should point at, and the Notion files it uses.

        A picture from this computer is uploaded first. A picture already stored in Notion (shown through
        Notion's /image/ address) keeps its original file. A web link stays a web link."""
        if images.is_local(url):
            return self.upload_image(block_id, space, url)
        parts = urlparse(url)
        if images.is_notion_host(url) and parts.path.startswith("/image/"):
            source = unquote(parts.path[len("/image/"):])
            old_id = (parse_qs(parts.query).get("id") or [""])[0]
            old = self.store.block(old_id) if old_id else None
            return source, list((old or {}).get("file_ids") or _file_ids(source))
        return url, []

    def upload_image(self: "InternalNotionClient", block_id: str, space: str, url: str) -> tuple[str, list]:
        """Upload a picture from this computer to Notion (as its web app does) -> (source, file ids)."""
        name, data = images.read_local(url)
        ctype = images.content_type(name, data)
        try:
            resp = self._post("getUploadFileUrl", {"bucket": "secure", "name": name, "contentType": ctype,
                                                   "record": {"table": "block", "id": block_id, "spaceId": space}},
                              retries=1)
        except NotionError as exc:
            raise images.ImageError(f"Notion did not accept the picture {name}. {exc}") from exc
        try:  # the upload address is a storage link: no Notion sign-in is sent to it
            if resp.get("signedPutUrl"):
                put = requests.put(resp["signedPutUrl"], data=data, headers={"Content-Type": ctype}, timeout=120)
            elif resp.get("signedUploadPostUrl"):
                put = requests.post(resp["signedUploadPostUrl"], data=resp.get("fields") or {},
                                    files={"file": (name, data, ctype)}, timeout=120)
            else:
                raise images.ImageError(f"Notion did not give an address to upload the picture {name} to.")
        except requests.RequestException as exc:
            raise images.ImageError(f"Uploading the picture {name} failed: {exc}") from exc
        if put.status_code >= 300:
            raise images.ImageError(f"Uploading the picture {name} failed ({put.status_code}).")
        source = resp.get("url") or ""
        if not source:
            raise images.ImageError(f"Notion did not say where the picture {name} was stored.")
        return source, _file_ids(source)

    def _content_ops(self, parent_id: str, space: str, blocks: list[Block]) -> list[dict]:
        ops: list[dict] = []
        after: Optional[str] = None
        for b in blocks:
            bid = _new_id()
            ops += self._block_ops(bid, parent_id, space, b)
            args = {"id": bid, "after": after} if after else {"id": bid}
            ops.append(self._op("block", parent_id, space, ["content"], "listAfter", args))
            after = bid
        return ops

    def _block_ops(self, bid: str, parent_id: str, space: str, b: Block) -> list[dict]:
        btype = _WRITE_TYPES.get(b.type)
        if not btype:
            raise NoteError(f"“{b.type}” content cannot be written to Notion.")
        now = _now_ms()
        record: dict = {"id": bid, "version": 1, "type": btype, "alive": True, "parent_id": parent_id,
                        "parent_table": "block", "space_id": space, "created_time": now, "last_edited_time": now,
                        "format": {}}
        props: dict = {}
        fmt = record["format"]
        if b.rich_text and b.type not in ("image", "bookmark"):
            props["title"] = decorated(b.rich_text)
        if b.type == "to_do":
            props["checked"] = [["Yes" if b.checked else "No"]]
        elif b.type == "code":
            props["language"] = [[b.language or "Plain Text"]]
        elif b.type == "callout":
            fmt["page_icon"] = b.icon or "💡"
        elif b.type == "image":
            source, file_ids = self._image_source(bid, space, b.url)
            props["source"] = [[source]]
            fmt["display_source"] = source
            if file_ids:
                record["file_ids"] = file_ids
            if b.caption:
                props["caption"] = decorated(b.caption)
        elif b.type == "bookmark":
            props["link"] = [[b.url]]
        if b.type == "table":
            width = max((len(r) for r in b.rows), default=0)
            columns = [f"c{n:03d}" for n in range(width)]
            fmt.update(table_block_column_order=columns, table_block_column_header=b.has_header_row)
            ops = [self._op("block", bid, space, [], "set", record)]
            after = None
            for row in b.rows:
                rid = _new_id()
                row_record = {"id": rid, "version": 1, "type": "table_row", "alive": True, "parent_id": bid,
                              "parent_table": "block", "space_id": space, "created_time": now,
                              "last_edited_time": now}
                ops.append(self._op("block", rid, space, [], "set", row_record))
                ops += [self._prop_op(rid, space, c, decorated(cell)) for c, cell in zip(columns, row)]
                ops.append(self._op("block", bid, space, ["content"], "listAfter",
                                    {"id": rid, "after": after} if after else {"id": rid}))
                after = rid
            return ops
        if "title" in props:
            record["properties"] = {"title": props.pop("title")}
        ops = [self._op("block", bid, space, [], "set", record)]
        ops += [self._prop_op(bid, space, key, value) for key, value in props.items()]
        if b.children:
            ops += self._content_ops(bid, space, b.children)
        return ops
