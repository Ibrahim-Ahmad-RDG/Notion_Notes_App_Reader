"""Export feeds to Markdown, HTML or Word (.docx) files."""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote

from notion_feed_reader.export import html as html_export
from notion_feed_reader.export import markdown as md_export
from notion_feed_reader.markdown_text import expand_markdown
from notion_feed_reader.models import Entry, Feed

FORMATS = {"markdown": ".md", "html": ".html", "docx": ".docx"}
FORMAT_LABELS = {"markdown": "Markdown (.md)", "html": "HTML (.html, standalone page)",
                 "docx": "Word document (.docx)"}


def _docx():
    """The Word exporter, imported only when needed (python-docx is a separate package)."""
    try:
        from notion_feed_reader.export import docx as docx_export
    except ImportError as exc:  # python-docx not installed
        raise RuntimeError("Word export needs the python-docx package (pip install python-docx).") from exc
    return docx_export


@dataclass
class ExportOptions:
    fmt: str = "markdown"          # "markdown" | "html" | "docx"
    per_entry: bool = False        # one file per note + index
    checked_only: bool = True      # ticked entries vs. every entry currently shown
    include_properties: bool = True
    include_body: bool = True
    interpret_markdown: bool = True  # format Markdown typed into Notion as plain text


def run_export(source, feed: Feed, entries: list[Entry], opts: ExportOptions, target: Path,
               progress: Callable[[int, int, str], None] = lambda *_: None,
               cancelled: Callable[[], bool] = lambda: False) -> Optional[list[Path]]:
    """Download missing page bodies, then write the files.

    Returns the written paths (index/combined file first), or None if cancelled.
    """
    todo = [e for e in entries if not e.body_loaded] if opts.include_body else []
    for i, e in enumerate(todo, start=1):
        if cancelled():
            return None
        progress(i - 1, len(todo), f"Downloading “{e.title}” ({i}/{len(todo)})…")
        e.blocks = source.load_body(e)
    progress(len(todo), len(todo), "Writing files…")
    if not opts.include_body:
        out = [replace(e, blocks=None) for e in entries]
    elif opts.interpret_markdown:
        out = [replace(e, blocks=expand_markdown(e.blocks)) for e in entries]
    else:
        out = entries
    if opts.per_entry:
        return write_per_entry(target, opts.fmt, feed.title, out, opts.include_properties,
                               feed.property_names, feed.url, opts.interpret_markdown)
    return [write_single(target, opts.fmt, feed.title, out, opts.include_properties,
                         feed.property_names, feed.url, opts.interpret_markdown)]


def safe_filename(name: str, max_len: int = 80) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip().strip(".")
    name = re.sub(r"\s+", " ", name)
    return (name[:max_len].rstrip() or "Untitled")


def render_feed(fmt: str, title: str, entries: list[Entry], include_properties: bool = True,
                property_order: Optional[list[str]] = None, source_url: str = "",
                interpret_markdown: bool = True) -> str:
    if fmt == "markdown":
        return md_export.feed_to_md(title, entries, include_properties, property_order, source_url,
                                    interpret_markdown)
    if fmt == "html":
        return html_export.feed_to_html(title, entries, include_properties, property_order, source_url,
                                        interpret_markdown)
    raise ValueError(f"Unknown format {fmt!r}")


def write_single(path: Path, fmt: str, title: str, entries: list[Entry], include_properties: bool = True,
                 property_order: Optional[list[str]] = None, source_url: str = "",
                 interpret_markdown: bool = True) -> Path:
    path = Path(path)
    if path.suffix.lower() != FORMATS[fmt]:
        path = path.with_suffix(FORMATS[fmt])
    if fmt == "docx":
        return _docx().write_feed(path, title, entries, include_properties, property_order, source_url,
                                  interpret_markdown)
    path.write_text(render_feed(fmt, title, entries, include_properties, property_order, source_url,
                                interpret_markdown), encoding="utf-8")
    return path


def write_per_entry(folder: Path, fmt: str, title: str, entries: list[Entry], include_properties: bool = True,
                    property_order: Optional[list[str]] = None, source_url: str = "",
                    interpret_markdown: bool = True) -> list[Path]:
    """One file per entry plus an index file linking to them."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ext = FORMATS[fmt]
    used: set[str] = set()
    written: list[Path] = []
    titles = [md_export.display_title(e, interpret_markdown) for e in entries]
    for entry, shown in zip(entries, titles):
        base = safe_filename(shown)
        name, n = base, 1
        while name.lower() in used:
            n += 1
            name = f"{base} ({n})"
        used.add(name.lower())
        path = folder / f"{name}{ext}"
        if fmt == "docx":
            _docx().write_entry(path, entry, include_properties, property_order, interpret_markdown)
            written.append(path)
            continue
        if fmt == "markdown":
            text = md_export.entry_to_md(entry, 1, include_properties, property_order, interpret_markdown)
        else:
            text = html_export.single_entry_html(entry, include_properties, property_order, interpret_markdown)
        path.write_text(text, encoding="utf-8")
        written.append(path)

    index_name = {"markdown": "README.md", "html": "index.html", "docx": "Index.docx"}[fmt]
    if index_name.lower() in used:
        index_name = "_index" + ext
    index = folder / index_name
    if fmt == "docx":
        _docx().write_index(index, title, [(t, p.name) for t, p in zip(titles, written)], source_url)
    elif fmt == "markdown":
        links = "\n".join(f"- [{md_export.escape(t)}](<{p.name}>)" for t, p in zip(titles, written))
        src = f"\n\nSource: {source_url}" if source_url else ""
        index.write_text(f"# {md_export.escape(title)}{src}\n\n{links}\n", encoding="utf-8")
    else:
        items = "".join(
            f'<li><a href="{quote(p.name)}">{html_export.esc(t)}</a></li>' for t, p in zip(titles, written)
        )
        index.write_text(html_export.page(title, f"<h1>{html_export.esc(title)}</h1><ul>{items}</ul>"),
                         encoding="utf-8")
    return [index] + written
