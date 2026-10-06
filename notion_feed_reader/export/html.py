"""Render feeds and entries as HTML.

``feed_to_html`` produces a standalone, self-contained page (inline CSS, light
and dark theme) suitable for sharing. ``entry_to_html_fragment`` produces the
simpler markup used by the in-app preview pane.
"""
from __future__ import annotations

import html
import re
from datetime import datetime
from typing import Optional

from notion_feed_reader.markdown_text import is_text_property, property_blocks, strip_markdown
from notion_feed_reader.models import Block, Entry, RichText, plain_text

_LIST_TAGS = {"bulleted_list_item": "ul", "numbered_list_item": "ol", "to_do": "ul"}


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def rich(parts: list[RichText]) -> str:
    out = []
    for p in parts:
        if not p.text:
            continue
        text = esc(p.text).replace("\n", "<br>")
        if p.code:
            text = f"<code>{text}</code>"
        if p.bold:
            text = f"<strong>{text}</strong>"
        if p.italic:
            text = f"<em>{text}</em>"
        if p.strike:
            text = f"<s>{text}</s>"
        if p.underline:
            text = f"<u>{text}</u>"
        if p.href:
            text = f'<a href="{esc(p.href)}">{text}</a>'
        out.append(text)
    return "".join(out)


def blocks_to_html(blocks: list[Block], heading_offset: int = 0) -> str:
    """Render blocks, grouping consecutive list items into <ul>/<ol>."""
    out: list[str] = []
    i = 0
    while i < len(blocks):
        b = blocks[i]
        tag = _LIST_TAGS.get(b.type)
        if tag:
            items = []
            while i < len(blocks) and blocks[i].type == b.type:
                items.append(_list_item(blocks[i], heading_offset))
                i += 1
            cls = ' class="todo"' if b.type == "to_do" else ""
            out.append(f"<{tag}{cls}>{''.join(items)}</{tag}>")
            continue
        out.append(block_to_html(b, heading_offset))
        i += 1
    return "\n".join(x for x in out if x)


def _list_item(b: Block, heading_offset: int) -> str:
    children = blocks_to_html(b.children, heading_offset) if b.children else ""
    text = rich(b.rich_text)
    if b.type == "to_do":
        box = "☑" if b.checked else "☐"
        text = f'<span class="box">{box}</span> ' + (f"<s>{text}</s>" if b.checked else text)
    return f"<li>{text}{children}</li>"


def block_to_html(b: Block, heading_offset: int = 0) -> str:
    text = rich(b.rich_text)
    children = blocks_to_html(b.children, heading_offset) if b.children else ""

    if b.type.startswith("heading_"):
        level = min(6, int(b.type[-1]) + heading_offset)
        return f"<h{level}>{text}</h{level}>{children}"
    if b.type == "paragraph":
        if not text and not children:
            return ""
        return f"<p>{text}</p>" + (f'<div class="indent">{children}</div>' if children else "")
    if b.type == "toggle":
        return f"<details><summary>{text}</summary>{children}</details>"
    if b.type == "quote":
        return f"<blockquote>{text}{children}</blockquote>"
    if b.type == "callout":
        icon = f'<span class="icon">{esc(b.icon)}</span>' if b.icon else ""
        return f'<div class="callout">{icon}<div>{text}{children}</div></div>'
    if b.type == "code":
        lang = esc(b.language.lower().replace(" ", ""))
        return f'<pre><code class="language-{lang}">{esc(plain_text(b.rich_text))}</code></pre>'
    if b.type == "divider":
        return "<hr>"
    if b.type == "equation":
        return f'<pre class="equation">{esc(plain_text(b.rich_text))}</pre>'
    if b.type == "image":
        if not b.url:
            return ""
        cap = rich(b.caption)
        alt = esc(plain_text(b.caption))
        return (f'<figure><img src="{esc(b.url)}" alt="{alt}" loading="lazy">'
                + (f"<figcaption>{cap}</figcaption>" if cap else "") + "</figure>")
    if b.type in ("bookmark", "embed", "file"):
        if not b.url:
            return ""
        label = rich(b.caption) or esc(b.url)
        return f'<p class="link"><a href="{esc(b.url)}">{label}</a></p>'
    if b.type == "child_page":
        return f'<p class="link">📄 <a href="{esc(b.url)}">{text}</a></p>'
    if b.type == "child_database":
        return f'<p class="link">🗃️ <a href="{esc(b.url)}">{text}</a> (database)</p>'
    if b.type == "table":
        return _table(b)
    return f"<p>{text}</p>" if text else ""


def _table(b: Block) -> str:
    if not b.rows:
        return ""
    rows = b.rows
    head = ""
    if b.has_header_row:
        head = "<thead><tr>" + "".join(f"<th>{rich(c)}</th>" for c in rows[0]) + "</tr></thead>"
        rows = rows[1:]
    body = "".join("<tr>" + "".join(f"<td>{rich(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="table-wrap"><table>{head}<tbody>{body}</tbody></table></div>'


def slug(text: str) -> str:
    s = re.sub(r"[^\w\- ]", "", text.lower()).strip().replace(" ", "-")
    return s or "entry"


def property_value_html(entry: Entry, name: str, interpret_markdown: bool = True) -> str:
    """A property value as HTML; text properties keep Notion formatting and render their Markdown."""
    value = entry.properties.get(name, "")
    if not is_text_property(entry.property_types.get(name)):
        return esc(value)
    blocks = property_blocks(value, entry.rich_properties.get(name), interpret_markdown)
    if len(blocks) == 1 and blocks[0].type == "paragraph" and not blocks[0].children:
        return rich(blocks[0].rich_text)
    return f'<div class="prop-md">{blocks_to_html(blocks, heading_offset=2)}</div>'


def _properties_html(entry: Entry, include_properties: bool, property_order: Optional[list[str]],
                     interpret_markdown: bool = True) -> str:
    rows = []
    if include_properties:
        for name in property_order or list(entry.properties):
            if entry.properties.get(name, ""):
                rows.append(f"<tr><th>{esc(name)}</th>"
                            f"<td>{property_value_html(entry, name, interpret_markdown)}</td></tr>")
    if entry.last_edited_time:
        rows.append(f"<tr><th>Last edited</th><td>{entry.last_edited_time.strftime('%Y-%m-%d %H:%M UTC')}</td></tr>")
    if entry.url:
        rows.append(f'<tr><th>Notion</th><td><a href="{esc(entry.url)}">Open in Notion</a></td></tr>')
    return f'<table class="props">{"".join(rows)}</table>' if rows else ""


def _title(entry: Entry, interpret_markdown: bool) -> str:
    return esc(strip_markdown(entry.title) if interpret_markdown else entry.title)


def entry_to_html(entry: Entry, anchor_id: str = "", heading_level: int = 2,
                  include_properties: bool = True, property_order: Optional[list[str]] = None,
                  interpret_markdown: bool = True) -> str:
    aid = f' id="{esc(anchor_id)}"' if anchor_id else ""
    body = blocks_to_html(entry.blocks or [], heading_offset=heading_level)
    return (f'<article class="entry"{aid}><h{heading_level}>{_title(entry, interpret_markdown)}</h{heading_level}>'
            f"{_properties_html(entry, include_properties, property_order, interpret_markdown)}"
            f'<div class="body">{body}</div></article>')


def entry_to_html_fragment(entry: Entry, property_order: Optional[list[str]] = None,
                           interpret_markdown: bool = True) -> str:
    """HTML for the in-app preview (Qt's rich-text engine supports a subset of HTML/CSS)."""
    if entry.blocks is None:
        body = "<p><i>Loading page content…</i></p>"
    elif not entry.blocks:
        body = "<p><i>This page has no content.</i></p>"
    else:
        body = blocks_to_html(entry.blocks, heading_offset=1)
    return (f"<h1>{_title(entry, interpret_markdown)}</h1>"
            f"{_properties_html(entry, True, property_order, interpret_markdown)}<hr>{body}")


PREVIEW_CSS = """
h1 { font-size: 20pt; } h2 { font-size: 16pt; } h3 { font-size: 13pt; }
table.props th { text-align: left; padding-right: 12px; color: #6b6b6b; }
pre { background: #f2f1ee; padding: 8px; }
code { background: #f2f1ee; }
blockquote { border-left: 3px solid #ccc; padding-left: 8px; }
table { border-collapse: collapse; } td, th { border: 1px solid #ddd; padding: 4px; }
"""

PAGE_CSS = """
:root {
  --bg: #ffffff; --fg: #1f2328; --muted: #656d76; --border: #d0d7de;
  --surface: #f6f8fa; --accent: #0969da; --callout: #f1f0ec;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0d1117; --fg: #e6edf3; --muted: #8d96a0; --border: #30363d;
    --surface: #161b22; --accent: #4493f8; --callout: #1f242c;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg);
  font: 16px/1.6 -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; }
main { max-width: 860px; margin: 0 auto; padding: 32px 16px 80px; }
header.doc { border-bottom: 1px solid var(--border); margin-bottom: 24px; }
header.doc p { color: var(--muted); margin-top: 0; }
a { color: var(--accent); }
nav.toc ol { padding-left: 20px; }
article.entry { border-top: 1px solid var(--border); padding-top: 8px; margin-top: 40px; }
table.props { border-collapse: collapse; margin: 8px 0 16px; font-size: 14px; }
table.props th { text-align: left; color: var(--muted); font-weight: 500; padding: 2px 16px 2px 0; vertical-align: top; }
table.props td { padding: 2px 0; }
table.props .prop-md > :first-child { margin-top: 0; } table.props .prop-md > :last-child { margin-bottom: 0; }
table.props .prop-md ul, table.props .prop-md ol { padding-left: 20px; }
pre { background: var(--surface); border: 1px solid var(--border); border-radius: 6px; padding: 12px; overflow-x: auto; }
code { font-family: ui-monospace, Consolas, monospace; font-size: 0.9em; }
:not(pre) > code { background: var(--surface); padding: 1px 4px; border-radius: 4px; }
blockquote { margin: 0; padding-left: 14px; border-left: 3px solid var(--border); color: var(--muted); }
.callout { display: flex; gap: 10px; background: var(--callout); border-radius: 6px; padding: 12px 14px; margin: 12px 0; }
.callout > div > p:first-child { margin-top: 0; } .callout > div > :last-child { margin-bottom: 0; }
.indent { margin-left: 24px; }
ul.todo { list-style: none; padding-left: 4px; }
details { margin: 8px 0; } summary { cursor: pointer; }
img { max-width: 100%; height: auto; border-radius: 4px; }
figure { margin: 16px 0; } figcaption { color: var(--muted); font-size: 14px; }
.table-wrap { overflow-x: auto; }
.table-wrap table { border-collapse: collapse; margin: 12px 0; }
.table-wrap th, .table-wrap td { border: 1px solid var(--border); padding: 6px 10px; text-align: left; vertical-align: top; }
.table-wrap thead { background: var(--surface); }
"""


def feed_to_html(title: str, entries: list[Entry], include_properties: bool = True,
                 property_order: Optional[list[str]] = None, source_url: str = "",
                 interpret_markdown: bool = True) -> str:
    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    ids: list[str] = []
    seen: dict[str, int] = {}
    for e in entries:
        s = slug(e.title)
        n = seen.get(s, 0)
        seen[s] = n + 1
        ids.append(s if n == 0 else f"{s}-{n}")

    toc = ""
    if len(entries) > 1:
        items = "".join(f'<li><a href="#{esc(a)}">{_title(e, interpret_markdown)}</a></li>'
                        for e, a in zip(entries, ids))
        toc = f'<nav class="toc"><h2>Contents</h2><ol>{items}</ol></nav>'
    source = f' — <a href="{esc(source_url)}">source</a>' if source_url else ""
    articles = "\n".join(
        entry_to_html(e, a, 2, include_properties, property_order, interpret_markdown) for e, a in zip(entries, ids)
    )
    header = (f'<header class="doc"><h1>{esc(title)}</h1>\n'
              f"<p>Exported {generated} from Notion{source} · {len(entries)} release note(s)</p></header>")
    return page(title, f"{header}\n{toc}\n{articles}")


def single_entry_html(entry: Entry, include_properties: bool = True,
                      property_order: Optional[list[str]] = None, interpret_markdown: bool = True) -> str:
    title = strip_markdown(entry.title) if interpret_markdown else entry.title
    return page(title, entry_to_html(entry, "", 1, include_properties, property_order, interpret_markdown))


def page(title: str, inner: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<style>{PAGE_CSS}</style>
</head>
<body>
<main>
{inner}
</main>
</body>
</html>
"""
