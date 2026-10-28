"""Interpret Markdown that was typed or pasted into Notion as plain text.

Notion converts Markdown shortcuts as you type, but text pasted from elsewhere
(notes written in an IDE, a ticket, a chat) often arrives as literal
``## Fixes``, ``- item`` or ``**bold**``. People also paste whole notes into
code blocks marked ``markdown``. ``expand_markdown`` turns such content into
real blocks so the preview, hover previews and exports show it formatted.

It works on the backend-neutral model and never changes the original blocks.
"""
from __future__ import annotations

import re
from dataclasses import replace
from functools import lru_cache
from typing import Optional

from notion_feed_reader.models import Block, RichText, plain_text

_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})\s*([\w+#.-]*)\s*$")
_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_HR = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
_LIST = re.compile(r"^(\s*)([-*+]|\d{1,3}[.)])\s+(?:\[([ xX])\]\s+)?(.*)$")
_QUOTE = re.compile(r"^\s{0,3}>\s?(.*)$")
_IMAGE = re.compile(r"^\s{0,3}!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?\s*\)\s*$")
_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
_CELL_SPLIT = re.compile(r"(?<!\\)\|")

_INLINE_HINT = re.compile(
    r"\*\*\S.*?\*\*|__\S.*?__|`[^`]+`|\[[^\]]+\]\([^)\s]+\)|~~\S.*?~~|<https?://[^>\s]+>"
    r"|(?<![\w*])\*[^\s*][^*]*?\*(?![\w*])|(?<!\w)_[^\s_][^_]*?_(?!\w)"
)
_ESCAPABLE = set("\\`*_{}[]()#+-.!|~<>")

MARKDOWN_LANGUAGES = {"markdown", "md"}


# ------------------------------------------------------------------ detection
def _is_block_line(line: str) -> bool:
    if _FENCE.match(line) or _HEADING.match(line) or _HR.match(line) or _QUOTE.match(line) or _IMAGE.match(line):
        return True
    if _TABLE_ROW.match(line):
        return True
    return bool(_LIST.match(line))


def has_block_syntax(text: str) -> bool:
    return any(_is_block_line(line) for line in text.split("\n"))


def has_inline_syntax(text: str) -> bool:
    return bool(_INLINE_HINT.search(text))


def _open_fence(text: str) -> Optional[str]:
    """The fence still open at the end of ``text``, if any."""
    fence = None
    for line in text.split("\n"):
        m = _FENCE.match(line)
        if not m:
            continue
        if fence is None:
            fence = m.group(1)
        elif m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not m.group(2):
            fence = None
    return fence


# -------------------------------------------------------------------- inline
_CODE = re.compile(r"(`+)(.+?)\1", re.S)
_LINK = re.compile(r"\[([^\]]+)\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
_AUTOLINK = re.compile(r"<(https?://[^>\s]+)>")
_BOLD = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*|(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w)", re.S)
_STRIKE = re.compile(r"~~(?=\S)(.+?)(?<=\S)~~", re.S)
_ITALIC = re.compile(r"\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?!\*)|(?<!\w)_(?=[^\s_])(.+?)(?<=[^\s_])_(?!\w)", re.S)


def parse_inline(text: str, base: Optional[RichText] = None) -> list[RichText]:
    """Parse inline Markdown into runs, inheriting styles from ``base``."""
    base = base or RichText("")
    out: list[RichText] = []
    buf: list[str] = []

    def style(**changes) -> RichText:
        return replace(base, text="", **changes)

    def flush() -> None:
        if buf:
            out.append(replace(base, text="".join(buf)))
            buf.clear()

    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text) and text[i + 1] in _ESCAPABLE:
            buf.append(text[i + 1])
            i += 2
            continue
        if ch in "`[<*_~":
            m = _CODE.match(text, i) if ch == "`" else None
            if m:
                flush()
                out.append(replace(style(code=True), text=m.group(2).strip() or m.group(2)))
                i = m.end()
                continue
            m = _LINK.match(text, i) if ch == "[" else None
            if m:
                flush()
                out.extend(parse_inline(m.group(1), style(href=m.group(2))))
                i = m.end()
                continue
            m = _AUTOLINK.match(text, i) if ch == "<" else None
            if m:
                flush()
                out.append(replace(style(href=m.group(1)), text=m.group(1)))
                i = m.end()
                continue
            for pattern, attr in ((_BOLD, "bold"), (_STRIKE, "strike"), (_ITALIC, "italic")):
                m = pattern.match(text, i)
                if m:
                    flush()
                    inner = m.group(1) if m.group(1) is not None else m.group(2)
                    out.extend(parse_inline(inner, style(**{attr: True})))
                    i = m.end()
                    break
            else:
                buf.append(ch)
                i += 1
            continue
        buf.append(ch)
        i += 1
    flush()
    return _merge(out)


def _merge(runs: list[RichText]) -> list[RichText]:
    merged: list[RichText] = []
    for r in runs:
        if not r.text:
            continue
        if merged and replace(merged[-1], text="") == replace(r, text=""):
            merged[-1] = replace(merged[-1], text=merged[-1].text + r.text)
        else:
            merged.append(r)
    return merged


def expand_inline(runs: list[RichText]) -> list[RichText]:
    """Apply inline Markdown to plain runs; runs Notion already formatted as code or links are kept."""
    out: list[RichText] = []
    for r in runs:
        if r.code or r.href or not has_inline_syntax(r.text):
            out.append(r)
        else:
            out.extend(parse_inline(r.text, r))
    return out


# --------------------------------------------------------------------- blocks
def _cells(line: str) -> list[str]:
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|") and not inner.endswith("\\|"):
        inner = inner[:-1]
    return [c.strip().replace("\\|", "|") for c in _CELL_SPLIT.split(inner)]


def parse_markdown(text: str, soft_breaks: bool = False) -> list[Block]:
    """Parse a Markdown document into blocks (the CommonMark subset people use in notes).

    Line breaks inside a paragraph or list item are kept, because text typed into Notion
    means them. For Markdown files wrapped at a fixed width (the guide, change logs), pass
    ``soft_breaks=True`` so they become spaces and the text flows to the window's width.
    """
    joiner = " " if soft_breaks else "\n"
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: list[Block] = []
    para: list[str] = []
    n = len(lines)

    def flush() -> None:
        if para:
            blocks.append(Block(type="paragraph", rich_text=parse_inline(joiner.join(l.strip() for l in para))))
            para.clear()

    i = 0
    while i < n:
        line = lines[i]
        if not line.strip():
            flush()
            i += 1
            continue

        m = _FENCE.match(line)
        if m:
            flush()
            fence, lang = m.group(1), m.group(2)
            body: list[str] = []
            i += 1
            while i < n:
                close = _FENCE.match(lines[i])
                if close and close.group(1)[0] == fence[0] and len(close.group(1)) >= len(fence) and not close.group(2):
                    break
                body.append(lines[i])
                i += 1
            i += 1  # closing fence (or end of text)
            code = "\n".join(body)
            if lang.lower() in MARKDOWN_LANGUAGES:
                blocks.extend(parse_markdown(code, soft_breaks))
            else:
                blocks.append(Block(type="code", rich_text=[RichText(code)], language=lang))
            continue

        m = _HEADING.match(line)
        if m:
            flush()
            level = min(3, len(m.group(1)))
            blocks.append(Block(type=f"heading_{level}", rich_text=parse_inline(m.group(2))))
            i += 1
            continue

        if _HR.match(line):
            flush()
            blocks.append(Block(type="divider"))
            i += 1
            continue

        m = _IMAGE.match(line)
        if m:
            flush()
            blocks.append(Block(type="image", url=m.group(2), caption=parse_inline(m.group(1))))
            i += 1
            continue

        if _TABLE_ROW.match(line) and i + 1 < n and _TABLE_SEP.match(lines[i + 1]):
            flush()
            rows = [_cells(line)]
            i += 2
            while i < n and _TABLE_ROW.match(lines[i]):
                rows.append(_cells(lines[i]))
                i += 1
            width = max(len(r) for r in rows)
            blocks.append(Block(type="table", has_header_row=True,
                                rows=[[parse_inline(c) for c in r + [""] * (width - len(r))] for r in rows]))
            continue

        m = _QUOTE.match(line)
        if m:
            flush()
            quoted: list[str] = []
            while i < n:
                mq = _QUOTE.match(lines[i])
                if not mq:
                    break
                quoted.append(mq.group(1))
                i += 1
            inner = parse_markdown("\n".join(quoted), soft_breaks)
            if quoted and quoted[0].startswith("💡 ") and inner and inner[0].type == "paragraph":
                # "> 💡 text" is how a Notion callout is written out (exports, the note editor).
                runs = inner[0].rich_text
                runs[0].text = runs[0].text[len("💡 "):] if runs and runs[0].text.startswith("💡 ") else runs[0].text
                blocks.append(Block(type="callout", icon="💡", rich_text=[r for r in runs if r.text],
                                    children=inner[1:]))
            elif inner and inner[0].type == "paragraph":
                blocks.append(Block(type="quote", rich_text=inner[0].rich_text, children=inner[1:]))
            else:
                blocks.append(Block(type="quote", children=inner))
            continue

        if _LIST.match(line):
            flush()
            items, i = _parse_list(lines, i, joiner)
            blocks.extend(items)
            continue

        para.append(line)
        i += 1
    flush()
    return blocks


def _parse_list(lines: list[str], i: int, joiner: str = "\n") -> tuple[list[Block], int]:
    root: list[Block] = []
    stack: list[tuple[int, Optional[Block]]] = [(-1, None)]
    n = len(lines)
    while i < n:
        line = lines[i]
        if not line.strip():
            j = i + 1
            while j < n and not lines[j].strip():
                j += 1
            if j < n and _LIST.match(lines[j]) and not _HR.match(lines[j]):
                i = j
                continue
            break
        m = _LIST.match(line)
        if m and not _HR.match(line):
            indent = len(m.group(1).expandtabs(4))
            marker, box, text = m.group(2), m.group(3), m.group(4)
            if box is not None:
                btype = "to_do"
            elif marker[0].isdigit():
                btype = "numbered_list_item"
            else:
                btype = "bulleted_list_item"
            block = Block(type=btype, rich_text=parse_inline(text), checked=(box or "").lower() == "x")
            while stack[-1][0] >= indent:
                stack.pop()
            parent = stack[-1][1]
            (parent.children if parent else root).append(block)
            stack.append((indent, block))
            i += 1
            continue
        last = stack[-1][1]
        if last is not None and line[:1] in (" ", "\t"):
            last.rich_text = last.rich_text + [RichText(joiner)] + parse_inline(line.strip())
            i += 1
            continue
        break
    return root, i


def _is_paragraph(b: Block) -> bool:
    return b.type == "paragraph" and not b.children


# Blocks whose own text may hold a whole pasted Markdown snippet (several lines).
_CONTAINER_TYPES = {"quote", "callout", "toggle", "bulleted_list_item", "numbered_list_item", "to_do",
                    "heading_1", "heading_2", "heading_3"}

# Notion property types holding free text (internal API, official API, our own columns).
TEXT_PROPERTY_TYPES = {"text", "rich_text", "title", ""}


def is_text_property(ptype: Optional[str]) -> bool:
    return (ptype or "") in TEXT_PROPERTY_TYPES


def property_blocks(text: str, runs: Optional[list[RichText]] = None, interpret: bool = True) -> list[Block]:
    """Blocks for showing a text property such as "Description".

    A single paragraph means the value can be shown inline; more blocks (lists,
    headings, tables written in Markdown) need to be shown as a small document.
    """
    runs = [r for r in (runs or [RichText(text)]) if r.text]
    if not runs:
        return []
    if not interpret:
        return [Block(type="paragraph", rich_text=runs)]
    plain = plain_text(runs)
    if has_block_syntax(plain):
        return parse_markdown(plain)
    return [Block(type="paragraph", rich_text=expand_inline(runs))]


@lru_cache(maxsize=8192)
def strip_markdown(text: str) -> str:
    """One line of plain text without Markdown syntax, for table cells.

    "## Fixes\\n- **Sync** bug\\n- Login" -> "Fixes · Sync bug · Login"
    """
    if not text:
        return text
    if not (has_block_syntax(text) or has_inline_syntax(text)):
        return " ".join(text.split()) if "\n" in text else text
    parts: list[str] = []

    def walk(blocks: list[Block]) -> None:
        for b in blocks:
            if b.type == "table":
                parts.extend(" | ".join(plain_text(c) for c in row) for row in b.rows)
            else:
                parts.append(plain_text(b.rich_text))
            walk(b.children)

    walk(parse_markdown(text))
    return " · ".join(" ".join(p.split()) for p in parts if p.strip())


def expand_markdown(blocks: Optional[list[Block]]) -> Optional[list[Block]]:
    """Return a copy of ``blocks`` with literal Markdown turned into real formatting."""
    if blocks is None:
        return None
    out: list[Block] = []
    i, n = 0, len(blocks)
    while i < n:
        b = blocks[i]
        text = plain_text(b.rich_text)

        if _is_paragraph(b) and has_block_syntax(text):
            # A run of Markdown-looking paragraphs (Notion stores each pasted line as
            # its own block) is parsed together so lists, tables and fences span them.
            segment = [text]
            j = i + 1
            while j < n and _is_paragraph(blocks[j]):
                nxt = plain_text(blocks[j].rich_text)
                if not (_open_fence("\n".join(segment)) or has_block_syntax(nxt)):
                    break
                segment.append(nxt)
                j += 1
            out.extend(parse_markdown("\n".join(segment)))
            i = j
            continue

        if b.type == "code" and b.language.strip().lower() in MARKDOWN_LANGUAGES:
            out.extend(parse_markdown(text))
            i += 1
            continue

        if b.type == "paragraph" and b.children and has_block_syntax(text):
            # A paragraph holding pasted Markdown, with nested blocks under it.
            parsed = parse_markdown(text) or [Block(type="paragraph")]
            last = parsed[-1]
            parsed[-1] = replace(last, children=last.children + (expand_markdown(b.children) or []))
            out.extend(parsed)
            i += 1
            continue

        if b.type in _CONTAINER_TYPES and "\n" in text and has_block_syntax(text):
            # e.g. a callout or toggle whose text is a multi-line Markdown snippet:
            # the first paragraph stays as its text, the rest become its children.
            parsed = parse_markdown(text)
            head: list[RichText] = []
            if parsed and parsed[0].type == "paragraph":
                head, parsed = parsed[0].rich_text, parsed[1:]
            out.append(replace(b, rich_text=head, caption=expand_inline(b.caption),
                               children=parsed + (expand_markdown(b.children) or [])))
            i += 1
            continue

        if b.type in ("code", "equation"):
            out.append(b)
        elif b.type == "table":
            out.append(replace(b, rows=[[expand_inline(c) for c in row] for row in b.rows]))
        else:
            out.append(replace(b, rich_text=expand_inline(b.rich_text), caption=expand_inline(b.caption),
                               children=expand_markdown(b.children) or []))
        i += 1
    return out
