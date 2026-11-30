"""Creating and editing notes: what can be written, and the Markdown editing helpers.

Both editions' note editors use this module; both Notion back ends turn a NoteDraft into
Notion pages (see create_note / update_note on each client).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from notion_feed_reader.markdown_text import parse_markdown
from notion_feed_reader.models import Block, Entry, Feed

# Field types the editor can write, and how the value is typed in.
EDITABLE_TYPES = {
    "text": "text", "rich_text": "text",
    "select": "choice", "status": "choice",
    "multi_select": "choices",
    "date": "date",
    "checkbox": "checkbox",
    "number": "number",
    "url": "text", "email": "text", "phone_number": "text",
}

# Content blocks a note can be written with (what the Markdown editor produces).
WRITABLE_BLOCKS = {"paragraph", "heading_1", "heading_2", "heading_3", "bulleted_list_item",
                   "numbered_list_item", "to_do", "toggle", "quote", "callout", "code", "divider",
                   "image", "bookmark", "table", "equation"}

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class NoteError(ValueError):
    """A draft that cannot be saved as it is (the message says what to fix)."""


@dataclass
class NoteDraft:
    title: str
    fields: dict[str, str] = field(default_factory=dict)   # field name -> value as typed
    markdown: str = ""
    content_editable: bool = True  # False: keep the note's page content as it is (only title/fields change)
    prepared_blocks: Optional[list[Block]] = None  # content from the rich editor (instead of Markdown)

    def blocks(self) -> list[Block]:
        return self.prepared_blocks if self.prepared_blocks is not None else parse_markdown(self.markdown)


@dataclass
class Permission:
    can_write: bool
    reason: str = ""  # why not, in words the user understands


def editable_fields(feed: Feed) -> list[str]:
    """The feed's fields the editor offers, in table order (formulas, people, relations... are read-only)."""
    return [n for n in feed.property_names if feed.property_types.get(n, "") in EDITABLE_TYPES]


def field_kind(feed: Feed, name: str) -> str:
    return EDITABLE_TYPES.get(feed.property_types.get(name, ""), "")


def choices_for(feed: Feed, name: str) -> list[str]:
    """Options for a select/status/multi-select field: the database's own, plus any value in use."""
    options = list(feed.property_options.get(name, []))
    for e in feed.entries:
        raw = e.properties.get(name, "")
        values = [v.strip() for v in raw.split(",")] if feed.property_types.get(name) == "multi_select" else [raw]
        options += [v for v in values if v and v not in options]
    return options


def validate(feed: Feed, draft: NoteDraft) -> NoteDraft:
    """Check and tidy a draft before it is sent to Notion; raises NoteError with a clear message."""
    title = draft.title.strip()
    if not title:
        raise NoteError("Give the note a title.")
    tidy: dict[str, str] = {}
    for name, value in draft.fields.items():
        kind = field_kind(feed, name)
        value = (value or "").strip()
        if not kind:
            continue  # not editable here: left as it is
        if kind == "date" and value and not _DATE.match(value):
            raise NoteError(f"{name}: type a date as YYYY-MM-DD, for example 2026-10-28.")
        if kind == "number" and value:
            try:
                float(value)
            except ValueError:
                raise NoteError(f"{name}: type a number.") from None
        if kind == "checkbox":
            value = "Yes" if value.lower() in ("yes", "true", "1", "on", "☑") else "No"
        if kind in ("choice", "choices") and value:
            known = choices_for(feed, name)
            picked = [v.strip() for v in value.split(",") if v.strip()] if kind == "choices" else [value]
            unknown = [v for v in picked if v not in known]
            if unknown and known:
                raise NoteError(f"{name}: “{unknown[0]}” is not one of this database's options "
                                f"({', '.join(known[:8])}{'…' if len(known) > 8 else ''}).")
            value = ", ".join(picked)
        tidy[name] = value
    return NoteDraft(title, tidy, draft.markdown.strip("\n") + ("\n" if draft.markdown.strip() else ""),
                     draft.content_editable, draft.prepared_blocks)


def keep_image_captions(blocks: list[Block], original: Optional[list[Block]]) -> list[Block]:
    """Give pictures the caption they had in the note (the editors show pictures, not their captions)."""
    captions: dict[str, list] = {}

    def collect(items: list[Block]) -> None:
        for b in items:
            if b.type == "image" and b.url and b.caption:
                captions.setdefault(b.url, b.caption)
            collect(b.children)

    def apply(items: list[Block]) -> None:
        for b in items:
            if b.type == "image" and not b.caption and b.url in captions:
                b.caption = captions[b.url]
            apply(b.children)
    collect(original or [])
    apply(blocks)
    return blocks


def unsupported_blocks(blocks: Optional[list[Block]]) -> list[str]:
    """Block types in a note's content that the editor could not write back (e.g. embedded databases)."""
    found: list[str] = []

    def walk(items: list[Block]) -> None:
        for b in items:
            if b.type not in WRITABLE_BLOCKS and b.type not in found:
                found.append(b.type)
            walk(b.children)
    walk(blocks or [])
    return found


BLOCK_NAMES = {"child_page": "sub-pages", "child_database": "databases", "file": "files",
               "embed": "embedded content", "unsupported": "special blocks"}


# ------------------------------------------------------------ managing notes
# Delete, duplicate and change a field on several notes at once: database notes only, so a page itself
# (or a page's sub-pages) is never deleted from here.
def can_manage(feed: Optional[Feed], permission: Optional[Permission], offline: bool = False) -> Permission:
    """Whether notes in ``feed`` can be deleted, duplicated and changed in bulk, and why not."""
    if feed is None:
        return Permission(False, "Open a database first.")
    if offline or feed.saved_at:
        return Permission(False, "Offline: saved copies can be read but not changed.")
    if feed.kind != "database":
        return Permission(False, "Deleting, duplicating and changing notes in bulk work in databases; "
                                 "this is a page.")
    if permission is None:
        return Permission(False, "Still checking your access to this database…")
    return permission if not permission.can_write else Permission(True)


def copy_title(title: str) -> str:
    return f"{title.strip() or 'Untitled'} (copy)"


def copy_draft(feed: Feed, entry: Entry) -> NoteDraft:
    """A new note's draft holding a copy of ``entry``: its fields and page content, and its title + (copy)."""
    draft = draft_from_entry(feed, entry)
    draft.title = copy_title(entry.title)
    return draft


def bulk_value(feed: Feed, name: str, value: str) -> str:
    """Check one field's value before it is set on several notes; returns it tidied (raises NoteError)."""
    if not field_kind(feed, name):
        raise NoteError(f"{name} cannot be changed here.")
    return validate(feed, NoteDraft("-", {name: value})).fields[name]


def notes_word(count: int) -> str:
    return f"{count} note" + ("" if count == 1 else "s")


def delete_question(entries: list[Entry], listed: int = 8) -> str:
    """The question asked before notes are moved to Notion's Trash, naming them."""
    names = "\n".join(f"•  {e.title or 'Untitled'}" for e in entries[:listed])
    more = f"\n…and {len(entries) - listed} more" if len(entries) > listed else ""
    return (f"Move {notes_word(len(entries))} to Notion's Trash?\n\n{names}{more}\n\n"
            "You can restore them from Trash in Notion.")


def draft_from_entry(feed: Feed, entry: Entry) -> NoteDraft:
    """A draft holding a note's current title, editable fields and page content (as Markdown)."""
    from notion_feed_reader.export.markdown import blocks_to_md
    fields = {n: entry.properties.get(n, "") for n in editable_fields(feed)}
    keep = not unsupported_blocks(entry.blocks)
    return NoteDraft(entry.title, fields, blocks_to_md(entry.blocks or []).strip() + "\n" if keep else "",
                     content_editable=keep)


# ------------------------------------------------------------ Markdown editing
# Each insert works on the editor's text and selection (character offsets) and returns the new text
# and selection, so both editions share the behaviour and it can be tested without a GUI.
INSERTS: list[tuple[str, str]] = [  # (key, menu label); "" = separator
    ("h1", "Heading 1"), ("h2", "Heading 2"), ("h3", "Heading 3"), ("", ""),
    ("bold", "Bold"), ("italic", "Italic"), ("strike", "Strikethrough"), ("code", "Inline code"),
    ("link", "Link…"), ("", ""),
    ("bullet", "Bulleted list"), ("number", "Numbered list"), ("todo", "To-do list"), ("", ""),
    ("quote", "Quote"), ("callout", "Callout"), ("codeblock", "Code block"), ("table", "Table"),
    ("divider", "Divider"), ("image", "Image (link)…"),
]

_WRAP = {"bold": ("**", "**", "bold text"), "italic": ("*", "*", "italic text"),
         "strike": ("~~", "~~", "struck text"), "code": ("`", "`", "code")}
_LINE_PREFIX = {"h1": "# ", "h2": "## ", "h3": "### ", "bullet": "- ", "number": "1. ", "todo": "- [ ] ",
                "quote": "> ", "callout": "> 💡 "}
TABLE_TEMPLATE = "| Column 1 | Column 2 |\n| --- | --- |\n| Cell | Cell |\n"


def insert_markdown(kind: str, text: str, start: int, end: int, url: str = "") -> tuple[str, int, int]:
    """Apply an Insert-menu item to ``text`` with the selection ``start``..``end``.

    Inline styles wrap the selection (or a placeholder that is left selected); line styles prefix
    every selected line; blocks are inserted on their own lines. Returns (text, start, end).
    """
    start, end = sorted((max(0, start), min(len(text), end)))
    selected = text[start:end]
    if kind in _WRAP:
        left, right, placeholder = _WRAP[kind]
        inner = selected or placeholder
        new = text[:start] + left + inner + right + text[end:]
        return new, start + len(left), start + len(left) + len(inner)
    if kind == "link":
        label = selected or "link text"
        target = url or "https://"
        new = text[:start] + f"[{label}]({target})" + text[end:]
        if url:
            return new, start, start + len(label) + len(target) + 4
        return new, start + len(label) + 3, start + len(label) + 3 + len(target)  # the URL is selected
    if kind in _LINE_PREFIX:
        line_start = text.rfind("\n", 0, start) + 1
        line_end = text.find("\n", end if end > start and text[end - 1:end] != "\n" else end)
        line_end = len(text) if line_end == -1 else line_end
        lines = text[line_start:line_end].split("\n")
        prefix = _LINE_PREFIX[kind]
        out = []
        for n, line in enumerate(lines):
            bare = re.sub(r"^(#{1,6} |[-*] \[[ xX]\] |[-*] |\d+\. |> 💡 |> )", "", line)
            p = f"{n + 1}. " if kind == "number" else prefix
            out.append(p + bare)
        block = "\n".join(out)
        new = text[:line_start] + block + text[line_end:]
        return new, line_start + len(block), line_start + len(block)
    block = {"codeblock": f"```\n{selected or 'code'}\n```", "table": TABLE_TEMPLATE.rstrip("\n"),
             "divider": "---", "image": f"![{selected or 'image'}]({url or 'https://'})"}.get(kind)
    if block is None:
        raise ValueError(f"Unknown insert: {kind}")
    before = "" if start == 0 or text[start - 1] == "\n" else "\n"
    before += "" if start == 0 or text[max(0, start - 2):start].endswith("\n\n") else "\n"
    after = "\n" if end < len(text) and text[end] != "\n" else ""
    new = text[:start] + before + block + "\n" + after + text[end:]
    caret = start + len(before) + len(block) + 1
    if kind == "codeblock" and not selected:
        first = start + len(before) + 4
        return new, first, first + 4  # "code" selected, ready to type over
    return new, caret, caret


# ------------------------------------------------------------------ note cards
def card_text(feed: Feed, entry: Entry, snippet_chars: int = 140) -> tuple[str, str, str]:
    """(title, snippet, details) for a note card: details are the date and status, joined."""
    title, snippet, date, status = card_parts(feed, entry, snippet_chars)
    return title, snippet, " · ".join(p for p in (date, status) if p)


def card_parts(feed: Feed, entry: Entry, snippet_chars: int = 140) -> tuple[str, str, str, str]:
    """(title, snippet, date, status) for a note card in the note list, Evernote style.

    The snippet is the longest filled-in text field (e.g. Description), or the start of the page
    content once it is loaded; the status is the note's status or first choice field.
    """
    from notion_feed_reader.markdown_text import strip_markdown
    from notion_feed_reader.models import plain_text

    # The longest text field is the descriptive one (a "Version" field holds "2.5.0", a "Description" a sentence).
    texts = [strip_markdown(entry.properties[n]) for n in feed.property_names
             if feed.property_types.get(n) in ("text", "rich_text") and entry.properties.get(n, "").strip()]
    snippet = max(texts, key=len) if texts else ""
    if not snippet and entry.blocks:
        snippet = " ".join(plain_text(b.rich_text) for b in entry.blocks if b.rich_text)
    snippet = " ".join(snippet.split())
    if len(snippet) > snippet_chars:
        snippet = snippet[:snippet_chars - 1].rstrip() + "…"
    date = next((entry.properties[n] for n in feed.property_names
                 if feed.property_types.get(n) == "date" and entry.properties.get(n)), "")
    if not date:
        when = entry.last_edited_time or entry.created_time
        date = when.strftime("%Y-%m-%d") if when else ""
    tag = next((entry.properties[n] for n in feed.property_names
                if feed.property_types.get(n) in ("status", "select") and entry.properties.get(n)), "")
    return entry.title or "Untitled", snippet, date, tag


CARD_TAG_FIELDS = ("status", "select", "multi_select")
MAX_CARD_LABELS = 5


def card_labels(feed: Feed, entry: Entry, date: str, status: str) -> list[tuple[str, str]]:
    """The small labels along the bottom of a note card, as (kind, text): the date ("date"), the status
    ("status") and the values of the other choice fields ("tag"), at most ``MAX_CARD_LABELS``."""
    labels = [("date", date)] if date else []
    if status:
        labels.append(("status", status))
    skipped_status = False
    for name in feed.property_names:
        if feed.property_types.get(name) not in CARD_TAG_FIELDS:
            continue
        value = entry.properties.get(name, "")
        if not value:
            continue
        if not skipped_status and value == status:
            skipped_status = True  # already shown as the status label
            continue
        for part in (p.strip() for p in value.split(",")):
            if part and (("tag", part) not in labels) and len(labels) < MAX_CARD_LABELS:
                labels.append(("tag", part))
    return labels[:MAX_CARD_LABELS]


@dataclass(frozen=True)
class CardSpacing:
    margin: int     # around each card
    pad: int        # inside a card
    gap: int        # between the title, the snippet and the labels
    label_gap: int  # between two labels
    radius: int


def card_spacing(width: int, line_height: int) -> CardSpacing:
    """Spacing for note cards in a list ``width`` pixels wide whose body text is ``line_height`` pixels:
    tighter in a narrow pane (a 14-inch laptop), roomier in a wide one, and in step with the text size,
    so a high-DPI screen gets proportionally larger gaps rather than squashed ones."""
    scale = max(0.75, min(2.5, line_height / 17))   # 17 px: 10 pt text at 100 % scaling
    room = width / scale                             # the width in 100 %-scaling pixels
    pad = 9 if room < 300 else 12 if room < 420 else 14 if room < 600 else 18
    margin = 4 if room < 300 else 6 if room < 600 else 8
    return CardSpacing(margin=round(margin * scale), pad=round(pad * scale), gap=round((4 if room < 300 else 6) * scale),
                       label_gap=round(6 * scale), radius=round(10 * scale))


def wrap_words(text: str, measure: Callable[[str], int], width: int, max_lines: int) -> list[str]:
    """Word-wrap ``text`` to ``width`` pixels (``measure`` gives a string's width) in at most ``max_lines``
    lines; a too-long word is cut, and the last line ends in "…" when text is left over."""
    width = max(width, 1)
    lines: list[str] = []
    line = ""
    for word in text.split():
        trial = f"{line} {word}" if line else word
        if not line or measure(trial) <= width:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    cut = len(lines) > max_lines
    lines = lines[:max_lines]
    out = []
    for i, ln in enumerate(lines):
        more = cut and i == len(lines) - 1
        if more or measure(ln) > width:
            while ln and measure(ln.rstrip() + "…") > width:
                ln = ln[:-1]
            ln = ln.rstrip() + "…"
        out.append(ln)
    return out


def flow_rows(widths: list[int], width: int, gap: int) -> list[list[int]]:
    """Place items of the given widths left to right, starting a new row when the next one does not fit;
    returns the item indices of each row (an item wider than a row gets a row of its own)."""
    rows: list[list[int]] = []
    used = 0
    for i, w in enumerate(widths):
        if rows and used + gap + w <= width:
            rows[-1].append(i)
            used += gap + w
        else:
            rows.append([i])
            used = w
    return rows
