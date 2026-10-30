"""Creating and editing notes through the official Notion API (integration token).

Documented endpoints: POST /pages creates a page (in a database or under a page) with up to 100
child blocks; PATCH /pages/{id} changes its properties; PATCH /blocks/{id}/children appends blocks
and DELETE /blocks/{id} removes one. The integration needs the "Insert content" and "Update content"
capabilities, and the page or database must be shared with it.
"""
from __future__ import annotations

import copy
from typing import TYPE_CHECKING

from notion_feed_reader import images

from notion_feed_reader.models import Block, Entry, Feed, RichText
from notion_feed_reader.notes import (NoteDraft, NoteError, Permission, bulk_value, field_kind, unsupported_blocks,
                                      validate)
from notion_feed_reader.notion import NotionError
from notion_feed_reader.notion.ids import to_uuid

if TYPE_CHECKING:  # pragma: no cover
    from notion_feed_reader.notion.official import OfficialNotionClient

UPLOADED = "notion-file-upload:"  # an image block's url after its picture was uploaded: this + the upload id
MAX_TEXT = 2000      # characters per rich-text object
MAX_CHILDREN = 100   # blocks per request
LANGUAGES = {"abap", "arduino", "bash", "basic", "c", "clojure", "coffeescript", "c++", "c#", "css", "dart",
             "diff", "docker", "elixir", "elm", "erlang", "flow", "fortran", "f#", "gherkin", "glsl", "go",
             "graphql", "groovy", "haskell", "html", "java", "javascript", "json", "julia", "kotlin", "latex",
             "less", "lisp", "livescript", "lua", "makefile", "markdown", "markup", "matlab", "mermaid", "nix",
             "objective-c", "ocaml", "pascal", "perl", "php", "plain text", "powershell", "prolog", "protobuf",
             "python", "r", "reason", "ruby", "rust", "sass", "scala", "scheme", "scss", "shell", "sql", "swift",
             "typescript", "vb.net", "verilog", "vhdl", "visual basic", "webassembly", "xml", "yaml"}
_ALIASES = {"js": "javascript", "ts": "typescript", "py": "python", "sh": "shell", "ps1": "powershell",
            "yml": "yaml", "cs": "c#", "cpp": "c++", "text": "plain text", "": "plain text"}


def rich_objects(parts: list[RichText]) -> list[dict]:
    out = []
    for p in parts:
        text = p.text
        while text:
            chunk, text = text[:MAX_TEXT], text[MAX_TEXT:]
            out.append({"type": "text", "text": {"content": chunk, "link": {"url": p.href} if p.href else None},
                        "annotations": {"bold": p.bold, "italic": p.italic, "strikethrough": p.strike,
                                        "underline": p.underline, "code": p.code}})
    return out


def block_object(b: Block) -> dict:
    t = b.type
    if t == "divider":
        return {"object": "block", "type": "divider", "divider": {}}
    if t == "image":
        if b.url.startswith(UPLOADED):
            return {"object": "block", "type": "image",
                    "image": {"type": "file_upload", "file_upload": {"id": b.url[len(UPLOADED):]},
                              "caption": rich_objects(b.caption)}}
        return {"object": "block", "type": "image",
                "image": {"type": "external", "external": {"url": b.url}, "caption": rich_objects(b.caption)}}
    if t == "bookmark":
        return {"object": "block", "type": "bookmark", "bookmark": {"url": b.url, "caption": rich_objects(b.caption)}}
    if t == "equation":
        return {"object": "block", "type": "equation", "equation": {"expression": "".join(r.text for r in b.rich_text)}}
    if t == "table":
        width = max((len(r) for r in b.rows), default=1)
        rows = [{"object": "block", "type": "table_row",
                 "table_row": {"cells": [rich_objects(c) for c in r] + [[] for _ in range(width - len(r))]}}
                for r in b.rows]
        return {"object": "block", "type": "table",
                "table": {"table_width": width, "has_column_header": b.has_header_row, "has_row_header": False,
                          "children": rows}}
    body: dict = {"rich_text": rich_objects(b.rich_text)}
    if t == "to_do":
        body["checked"] = b.checked
    elif t == "code":
        lang = _ALIASES.get(b.language.lower(), b.language.lower())
        body["language"] = lang if lang in LANGUAGES else "plain text"
    elif t == "callout":
        body["icon"] = {"type": "emoji", "emoji": b.icon or "💡"}
    if b.children and t not in ("code",):
        body["children"] = [block_object(c) for c in b.children]
    return {"object": "block", "type": t, t: body}


def _notion_file(url: str) -> bool:
    """A file stored in Notion (a signed storage link that expires), as the official API returns them."""
    return "amazonaws.com" in url or "file.notion.so" in url or "prod-files-secure" in url


class OfficialWriter:
    """Write support, mixed into OfficialNotionClient."""

    def permission(self: "OfficialNotionClient", feed: Feed) -> Permission:
        # The API does not say in advance what an integration may change; Notion answers when saving.
        return Permission(True)

    def create_note(self: "OfficialNotionClient", feed: Feed, draft: NoteDraft) -> str:
        draft = validate(feed, draft)
        if feed.kind == "database":
            db = self._request("GET", f"databases/{to_uuid(feed.id)}")
            title_prop = next((n for n, spec in (db.get("properties") or {}).items() if spec.get("type") == "title"),
                              "Name")
            parent = {"database_id": to_uuid(feed.id)}
            properties = self._encode_fields(feed, draft)
        else:
            title_prop, parent, properties = "title", {"page_id": to_uuid(feed.id)}, {}
        properties[title_prop] = {"title": rich_objects([RichText(draft.title)])}
        children = [block_object(b) for b in self._upload_images(draft.blocks())]
        page = self._write("POST", "pages", {"parent": parent, "properties": properties,
                                              "children": children[:MAX_CHILDREN]})
        self._append(page["id"], children[MAX_CHILDREN:])
        return page["id"]

    def update_note(self: "OfficialNotionClient", feed: Feed, entry: Entry, draft: NoteDraft) -> str:
        draft = validate(feed, draft)
        page = self._request("GET", f"pages/{to_uuid(entry.id)}")
        title_prop = next((n for n, p in (page.get("properties") or {}).items() if p.get("type") == "title"), "title")
        properties = self._encode_fields(feed, draft) if feed.kind == "database" else {}
        properties[title_prop] = {"title": rich_objects([RichText(draft.title)])}
        self._write("PATCH", f"pages/{page['id']}", {"properties": properties})
        if draft.content_editable:
            if entry.blocks is None or unsupported_blocks(entry.blocks):
                raise NoteError("This note's page content was not loaded, or has parts the editor cannot "
                                "keep; only its title and fields can be saved.")
            new_blocks = self._upload_images(draft.blocks())  # before deleting anything
            for child in self._paginate("GET", f"blocks/{page['id']}/children"):
                self._write("DELETE", f"blocks/{child['id']}", None)
            self._append(page["id"], [block_object(b) for b in new_blocks])
        return page["id"]

    def delete_notes(self: "OfficialNotionClient", feed: Feed, entries: list[Entry]) -> int:
        """Move notes to Notion's Trash (archive them; they can be restored from Trash in Notion)."""
        for entry in entries:
            self._write("PATCH", f"pages/{to_uuid(entry.id)}", {"archived": True})
        return len(entries)

    def set_field(self: "OfficialNotionClient", feed: Feed, entries: list[Entry], name: str, value: str) -> int:
        """Set one field to the same value on several notes of a database."""
        value = bulk_value(feed, name, value)
        properties = self._encode_fields(feed, NoteDraft("-", {name: value}))
        if not properties:
            raise NoteError(f"{name} cannot be changed here.")
        for entry in entries:
            self._write("PATCH", f"pages/{to_uuid(entry.id)}", {"properties": properties})
        return len(entries)

    # ------------------------------------------------------------ helpers
    def _upload_images(self: "OfficialNotionClient", blocks: list[Block]) -> list[Block]:
        """Upload pictures from this computer, and re-upload pictures stored in Notion (their links
        expire), with Notion's File Upload API; returns copies of the blocks pointing at the uploads."""
        blocks = copy.deepcopy(blocks)

        def walk(items: list[Block]) -> None:
            for b in items:
                if b.type == "image" and b.url and (images.is_local(b.url) or _notion_file(b.url)):
                    if images.is_local(b.url):
                        name, data = images.read_local(b.url)
                    else:
                        data = self.fetch_image(b.url)
                        name = b.url.split("?")[0].rsplit("/", 1)[-1] or "image"
                    b.url = UPLOADED + self.upload_file(name, data)
                walk(b.children)
        walk(blocks)
        return blocks

    def upload_file(self: "OfficialNotionClient", name: str, data: bytes) -> str:
        """Upload a file with the File Upload API -> its id (to use in a block within the hour)."""
        from notion_feed_reader.notion.official import API_URL
        ctype = images.content_type(name, data)
        created = self._write("POST", "file_uploads", {"filename": name, "content_type": ctype})
        upload_id = created.get("id", "")
        try:
            resp = self.session.post(created.get("upload_url") or f"{API_URL}file_uploads/{upload_id}/send",
                                     files={"file": (name, data, ctype)}, timeout=120,
                                     headers={"Content-Type": None})  # let requests set the multipart type
        except Exception as exc:
            raise images.ImageError(f"Uploading the picture {name} failed: {exc}") from exc
        if resp.status_code >= 300:
            raise images.ImageError(f"Notion did not accept the picture {name} ({resp.status_code}): "
                                    f"{resp.text[:200]}")
        return upload_id

    def _append(self: "OfficialNotionClient", page_id: str, children: list[dict]) -> None:
        for start in range(0, len(children), MAX_CHILDREN):
            self._write("PATCH", f"blocks/{page_id}/children", {"children": children[start:start + MAX_CHILDREN]})

    def _write(self: "OfficialNotionClient", method: str, path: str, body):
        try:
            return self._request(method, path, json=body)
        except NotionError as exc:
            if "(403)" in str(exc) or "restricted_resource" in str(exc):
                raise NotionError("Notion refused the change: the integration needs the “Insert content” and "
                                  "“Update content” capabilities, and access to this page.") from exc
            raise

    @staticmethod
    def _encode_fields(feed: Feed, draft: NoteDraft) -> dict:
        from notion_feed_reader.markdown_text import parse_inline
        out: dict = {}
        for name, value in draft.fields.items():
            ptype, kind = feed.property_types.get(name, ""), field_kind(feed, name)
            if not kind:
                continue
            if ptype in ("text", "rich_text"):
                out[name] = {"rich_text": rich_objects(parse_inline(value)) if value else []}
            elif ptype in ("select", "status"):
                out[name] = {ptype: {"name": value} if value else None}
            elif ptype == "multi_select":
                out[name] = {"multi_select": [{"name": v.strip()} for v in value.split(",") if v.strip()]}
            elif ptype == "date":
                out[name] = {"date": {"start": value} if value else None}
            elif ptype == "checkbox":
                out[name] = {"checkbox": value == "Yes"}
            elif ptype == "number":
                out[name] = {"number": float(value) if value else None}
            else:  # url, email, phone_number
                out[name] = {ptype: value or None}
        return out
