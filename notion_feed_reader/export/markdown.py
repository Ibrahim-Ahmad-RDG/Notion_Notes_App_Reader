"""Render feeds and entries as GitHub-flavoured Markdown."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

from notion_feed_reader.markdown_text import is_text_property, property_blocks, strip_markdown
from notion_feed_reader.models import Block, Entry, RichText, plain_text

_ESCAPE = re.compile(r"([\\`*_\[\]<>])")
_LIST_TYPES = {"bulleted_list_item", "numbered_list_item", "to_do"}


def escape(text: str) -> str:
    return _ESCAPE.sub(r"\\\1", text)


def _wrap(text: str, marker: str, closing: Optional[str] = None) -> str:
    """Wrap text in a marker, keeping surrounding whitespace outside it.

    "**bold **" does not render in Markdown, "**bold** " does.
    """
    stripped = text.strip()
    if not stripped:
        return text
    lead = text[: len(text) - len(text.lstrip())]
    trail = text[len(text.rstrip()):]
    return f"{lead}{marker}{stripped}{closing if closing is not None else marker}{trail}"


def rich(parts: list[RichText]) -> str:
    out = []
    for p in parts:
        if not p.text:
            continue
        if p.code:
            ticks = "``" if "`" in p.text else "`"
            text = _wrap(p.text, ticks)
        else:
            text = escape(p.text)
            if p.bold:
                text = _wrap(text, "**")
            if p.italic:
                text = _wrap(text, "*")
            if p.strike:
                text = _wrap(text, "~~")
            if p.underline:
                text = _wrap(text, "<u>", "</u>")
        if p.href:
            text = f"[{text}]({p.href})"
        out.append(text)
    return "".join(out).replace("\n", "  \n")


def _indent(text: str, prefix: str) -> str:
    return "\n".join(prefix + line if line else line for line in text.split("\n"))


def blocks_to_md(blocks: list[Block], heading_offset: int = 0) -> str:
    chunks: list[str] = []
    prev_type = None
    number = 0
    for block in blocks:
        number = number + 1 if block.type == "numbered_list_item" and prev_type == "numbered_list_item" else 1
        text = block_to_md(block, heading_offset, number)
        if text is None:
            continue
        # Keep consecutive list items tight; everything else gets a blank line.
        sep = "\n" if (prev_type in _LIST_TYPES and block.type in _LIST_TYPES) else "\n\n"
        chunks.append((sep if chunks else "") + text)
        prev_type = block.type
    return "".join(chunks)


def block_to_md(b: Block, heading_offset: int = 0, number: int = 1) -> Optional[str]:
    text = rich(b.rich_text)
    children = blocks_to_md(b.children, heading_offset) if b.children else ""

    if b.type.startswith("heading_"):
        level = min(6, int(b.type[-1]) + heading_offset)
        out = f"{'#' * level} {text}"
        return out + ("\n\n" + children if children else "")
    if b.type == "paragraph":
        return text + ("\n\n" + _indent(children, "    ") if children else "") if (text or children) else None
    if b.type in _LIST_TYPES:
        if b.type == "bulleted_list_item":
            marker = "- "
        elif b.type == "numbered_list_item":
            marker = f"{number}. "
        else:
            marker = f"- [{'x' if b.checked else ' '}] "
        out = marker + text
        if children:
            out += "\n" + _indent(children, " " * len(marker))
        return out
    if b.type == "toggle":
        body = f"\n\n{children}\n\n" if children else "\n\n"
        return f"<details>\n<summary>{text}</summary>{body}</details>"
    if b.type in ("quote", "callout"):
        head = f"{b.icon} {text}".strip() if b.type == "callout" else text
        body = head + ("\n\n" + children if children else "")
        return _indent(body, "> ").replace("\n\n", "\n>\n")
    if b.type == "code":
        code = plain_text(b.rich_text)
        fence = "````" if "```" in code else "```"
        return f"{fence}{b.language.lower().replace(' ', '')}\n{code}\n{fence}"
    if b.type == "divider":
        return "---"
    if b.type == "equation":
        return f"$$\n{plain_text(b.rich_text)}\n$$"
    if b.type == "image":
        return f"![{escape(plain_text(b.caption))}]({b.url})" if b.url else None
    if b.type in ("bookmark", "embed", "file"):
        if not b.url:
            return None
        label = rich(b.caption) or escape(b.url)
        return f"[{label}]({b.url})"
    if b.type == "child_page":
        return f"📄 [{text}]({b.url})" if b.url else f"📄 {text}"
    if b.type == "child_database":
        return f"🗃️ [{text}]({b.url}) (database)" if b.url else f"🗃️ {text} (database)"
    if b.type == "table":
        return _table(b)
    return text or None


def _cell(parts: list[RichText]) -> str:
    return rich(parts).replace("|", "\\|").replace("  \n", "<br>") or " "


def _table(b: Block) -> Optional[str]:
    if not b.rows:
        return None
    width = max(len(r) for r in b.rows)
    rows = [[_cell(c) for c in r] + [" "] * (width - len(r)) for r in b.rows]
    if b.has_header_row:
        header, body = rows[0], rows[1:]
    else:
        header, body = [" "] * width, rows
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * width]
    lines += ["| " + " | ".join(r) + " |" for r in body]
    return "\n".join(lines)


def display_title(entry: Entry, interpret_markdown: bool = True) -> str:
    return strip_markdown(entry.title) if interpret_markdown else entry.title


def property_value_md(entry: Entry, name: str, interpret_markdown: bool = True) -> str:
    """A property value as Markdown: text properties keep their formatting; lists etc. are nested."""
    value = entry.properties.get(name, "")
    if not is_text_property(entry.property_types.get(name)):
        return escape(value)
    blocks = property_blocks(value, entry.rich_properties.get(name), interpret_markdown)
    if len(blocks) == 1 and blocks[0].type == "paragraph" and not blocks[0].children:
        return rich(blocks[0].rich_text)
    # Nested under the property's list item: indent by the "- " marker width.
    return "\n\n" + _indent(blocks_to_md(blocks, heading_offset=3), "  ")


def entry_to_md(entry: Entry, heading_level: int = 2, include_properties: bool = True,
                property_order: Optional[list[str]] = None, interpret_markdown: bool = True) -> str:
    lines = [f"{'#' * heading_level} {escape(display_title(entry, interpret_markdown))}", ""]
    meta = []
    if include_properties:
        for name in property_order or list(entry.properties):
            if entry.properties.get(name, ""):
                value = property_value_md(entry, name, interpret_markdown)
                if value.startswith("\n"):  # structured value nested under the bullet
                    meta.append(f"- **{escape(name)}:**{value}\n")
                else:
                    meta.append(f"- **{escape(name)}:** {value}")
    if entry.last_edited_time:
        meta.append(f"- **Last edited:** {entry.last_edited_time.strftime('%Y-%m-%d %H:%M UTC')}")
    if entry.url:
        meta.append(f"- **Notion:** [Open in Notion]({entry.url})")
    if meta:
        lines += meta + [""]
    if entry.blocks:
        lines.append(blocks_to_md(entry.blocks, heading_offset=heading_level))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def anchor(title: str) -> str:
    """GitHub-style heading anchor."""
    slug = re.sub(r"[^\w\- ]", "", title.lower()).strip().replace(" ", "-")
    return slug


def feed_to_md(title: str, entries: list[Entry], include_properties: bool = True,
               property_order: Optional[list[str]] = None, source_url: str = "",
               interpret_markdown: bool = True) -> str:
    out = [f"# {escape(title)}", ""]
    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    out.append(f"_Exported {generated} from Notion{f' — [source]({source_url})' if source_url else ''}. "
               f"{len(entries)} release note(s)._")
    out.append("")
    if len(entries) > 1:
        out.append("## Contents")
        out.append("")
        seen: dict[str, int] = {}
        for e in entries:
            shown = display_title(e, interpret_markdown)
            a = anchor(shown)
            n = seen.get(a, 0)
            seen[a] = n + 1
            out.append(f"- [{escape(shown)}](#{a if n == 0 else f'{a}-{n}'})")
        out.append("")
    sections = [entry_to_md(e, 2, include_properties, property_order, interpret_markdown) for e in entries]
    return "\n".join(out) + "\n---\n\n".join(sections)
