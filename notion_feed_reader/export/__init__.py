"""Export feeds to Markdown or HTML files."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from notion_feed_reader.export import html as html_export
from notion_feed_reader.export import markdown as md_export
from notion_feed_reader.models import Entry

FORMATS = {"markdown": ".md", "html": ".html"}


def safe_filename(name: str, max_len: int = 80) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip().strip(".")
    name = re.sub(r"\s+", " ", name)
    return (name[:max_len].rstrip() or "Untitled")


def render_feed(fmt: str, title: str, entries: list[Entry], include_properties: bool = True,
                property_order: Optional[list[str]] = None, source_url: str = "") -> str:
    if fmt == "markdown":
        return md_export.feed_to_md(title, entries, include_properties, property_order, source_url)
    if fmt == "html":
        return html_export.feed_to_html(title, entries, include_properties, property_order, source_url)
    raise ValueError(f"Unknown format {fmt!r}")


def write_single(path: Path, fmt: str, title: str, entries: list[Entry], include_properties: bool = True,
                 property_order: Optional[list[str]] = None, source_url: str = "") -> Path:
    path = Path(path)
    if path.suffix.lower() != FORMATS[fmt]:
        path = path.with_suffix(FORMATS[fmt])
    path.write_text(render_feed(fmt, title, entries, include_properties, property_order, source_url),
                    encoding="utf-8")
    return path


def write_per_entry(folder: Path, fmt: str, title: str, entries: list[Entry], include_properties: bool = True,
                    property_order: Optional[list[str]] = None, source_url: str = "") -> list[Path]:
    """One file per entry plus an index file linking to them."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ext = FORMATS[fmt]
    used: set[str] = set()
    written: list[Path] = []
    for entry in entries:
        base = safe_filename(entry.title)
        name, n = base, 1
        while name.lower() in used:
            n += 1
            name = f"{base} ({n})"
        used.add(name.lower())
        path = folder / f"{name}{ext}"
        if fmt == "markdown":
            text = md_export.entry_to_md(entry, 1, include_properties, property_order)
        else:
            text = html_export.single_entry_html(entry, include_properties, property_order)
        path.write_text(text, encoding="utf-8")
        written.append(path)

    index_name = "README.md" if fmt == "markdown" else "index.html"
    if index_name.lower() in used:
        index_name = "_index" + ext
    index = folder / index_name
    if fmt == "markdown":
        links = "\n".join(f"- [{md_export.escape(e.title)}](<{p.name}>)" for e, p in zip(entries, written))
        src = f"\n\nSource: {source_url}" if source_url else ""
        index.write_text(f"# {md_export.escape(title)}{src}\n\n{links}\n", encoding="utf-8")
    else:
        items = "".join(
            f'<li><a href="{quote(p.name)}">{html_export.esc(e.title)}</a></li>' for e, p in zip(entries, written)
        )
        index.write_text(html_export.page(title, f"<h1>{html_export.esc(title)}</h1><ul>{items}</ul>"),
                         encoding="utf-8")
    return [index] + written
