"""Render a note into a tk.Text widget.

Tk has no HTML widget, so the backend-neutral Block model is drawn directly
with text tags: fonts for headings and inline styles, margins for nesting,
and clickable tags for links.
"""
from __future__ import annotations

import base64
import textwrap
import time
import tkinter as tk
import webbrowser
from dataclasses import replace
from pathlib import Path
from tkinter import font as tkfont
from typing import Callable, Optional

from notion_feed_reader.markdown_text import is_text_property, property_blocks, strip_markdown
from notion_feed_reader.models import Block, Entry, RichText, plain_text
from notion_feed_reader.themes import Theme
from notion_feed_reader.tk_ui import theming

INDENT = 22
BULLETS = ("•", "◦", "▪")
# Heading sizes relative to the body text size (title, h1, h2, h3).
HEADING_STEPS = {0: 8, 1: 5, 2: 3, 3: 2}
TABLE_SEP = " │ "
MIN_COLUMN = 6  # characters


def _smaller_headings(b: Block) -> Block:
    """Headings inside a property value should not outrank the page title."""
    if b.type in ("heading_1", "heading_2"):
        b = replace(b, type="heading_3")
    return replace(b, children=[_smaller_headings(c) for c in b.children])


class PreviewRenderer:
    def __init__(self, text: tk.Text) -> None:
        self.text = text
        base = tkfont.nametofont("TkDefaultFont").actual()
        self.family = base["family"]
        self.size = 10
        self.mono = tkfont.nametofont("TkFixedFont").actual()["family"]
        self._measure_font = tkfont.Font(family=self.family, size=self.size)
        self._font_tags: set[str] = set()
        self._indent_tags: set[str] = set()
        self._links: dict[str, str] = {}
        self._bullet_offset = 0
        self._images: list[tk.PhotoImage] = []  # images shown in the text must stay referenced
        self.image_errors: list[str] = []         # local pictures that could not be shown, and why
        self.image_loader = None                    # TkImageLoader: pictures from the web and from Notion
        self.on_image_ready: Optional[Callable[[], None]] = None  # redraw when a picture has arrived
        # Tables are laid out for the current width, so a document with tables is redrawn on resize.
        self._redraw: Optional[Callable[[], None]] = None
        self._has_tables = False
        self._drawn_width = 0
        self._resize_job: Optional[str] = None
        text.bind("<Configure>", self._on_resize, add="+")

        t = text
        t.configure(wrap="word", padx=14, pady=10, spacing1=2, spacing3=2, cursor="arrow")
        t.tag_configure("underline", underline=True)
        t.tag_configure("strike", overstrike=True)
        t.tag_configure("link", underline=True)
        t.tag_configure("block_code", lmargin1=INDENT, lmargin2=INDENT, rmargin=INDENT, spacing1=0, spacing3=0)
        t.tag_configure("quote", lmargin1=INDENT, lmargin2=INDENT)
        t.tag_configure("callout", lmargin1=INDENT // 2, lmargin2=INDENT // 2)
        t.tag_configure("heading", spacing1=10, spacing3=4)
        t.tag_configure("table", spacing1=0, spacing3=0)  # rows are laid out to fit the width
        t.tag_bind("link", "<Enter>", lambda _e: t.configure(cursor="hand2"))
        t.tag_bind("link", "<Leave>", lambda _e: t.configure(cursor="arrow"))
        self.apply_theme(theming.current())

    def set_base_size(self, size: int) -> None:
        """Body text size in points; headings scale with it."""
        self.size = int(size)
        self._measure_font.configure(size=self.size)

    def _heading_size(self, level: int) -> int:
        return self.size + HEADING_STEPS.get(level, 2)

    def apply_theme(self, th: Theme) -> None:
        """Colours of the text widget and of every formatting tag."""
        t = self.text
        t.configure(background=th.surface, foreground=th.text, insertbackground=th.text,
                    selectbackground=th.accent, selectforeground=th.accent_text,
                    highlightbackground=th.border, highlightcolor=th.accent)
        for tag in ("muted", "prop_name", "quote"):
            t.tag_configure(tag, foreground=th.muted)
        t.tag_configure("inline_code", background=th.code_bg)
        t.tag_configure("block_code", background=th.code_bg)
        t.tag_configure("callout", background=th.callout_bg)
        t.tag_configure("link", foreground=th.link)
        t.tag_configure("divider", foreground=th.border)

    # ------------------------------------------------------------ tag helpers
    def _font_tag(self, size: int, bold: bool = False, italic: bool = False, mono: bool = False) -> str:
        name = f"font_{size}_{int(bold)}{int(italic)}{int(mono)}"
        if name not in self._font_tags:
            style = " ".join(s for s, on in (("bold", bold), ("italic", italic)) if on)
            family = self.mono if mono else self.family
            self.text.tag_configure(name, font=(family, size - (1 if mono else 0), style) if style
                                    else (family, size - (1 if mono else 0)))
            self._font_tags.add(name)
        return name

    def _indent_tag(self, level: int, hang: int = 0) -> str:
        name = f"indent_{level}_{hang}"
        if name not in self._indent_tags:
            self.text.tag_configure(name, lmargin1=level * INDENT, lmargin2=level * INDENT + hang)
            self._indent_tags.add(name)
        return name

    def _link_tag(self, url: str) -> str:
        name = f"href_{len(self._links)}"
        self._links[name] = url
        self.text.tag_bind(name, "<Button-1>", lambda _e, u=url: webbrowser.open(u))
        return name

    def _insert(self, text: str, *tags: str) -> None:
        self.text.insert("end", text, tuple(t for t in tags if t))

    def _runs(self, parts: list[RichText], size: Optional[int] = None, bold: bool = False,
              extra: tuple[str, ...] = ()) -> None:
        size = size or self.size
        for p in parts:
            if not p.text:
                continue
            tags = [self._font_tag(size, bold or p.bold, p.italic, p.code), *extra]
            if p.code:
                tags.append("inline_code")
            if p.underline:
                tags.append("underline")
            if p.strike:
                tags.append("strike")
            if p.href:
                tags += ["link", self._link_tag(p.href)]
            self._insert(p.text, *tags)

    # ----------------------------------------------------------------- render
    def clear(self, message: str = "") -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        for name in self._links:
            self.text.tag_delete(name)
        self._links.clear()
        self._images = []
        self.image_errors = []
        self._redraw = None
        self._has_tables = False
        if message:
            self._insert(message, "muted", self._font_tag(self.size, italic=True))
        self.text.configure(state="disabled")

    def render(self, entry: Entry, property_order: Optional[list[str]] = None,
               interpret_markdown: bool = True) -> None:
        self.clear()
        self.text.configure(state="normal")
        title = strip_markdown(entry.title) if interpret_markdown else entry.title
        self._insert(title + "\n", self._font_tag(self._heading_size(0), bold=True), "heading")

        for name in property_order or list(entry.properties):
            value = entry.properties.get(name, "")
            if not value:
                continue
            self._insert(f"{name}:  ", "prop_name", self._font_tag(self.size))
            if not is_text_property(entry.property_types.get(name)):
                self._insert(value + "\n", self._font_tag(self.size))
                continue
            blocks = property_blocks(value, entry.rich_properties.get(name), interpret_markdown)
            if len(blocks) == 1 and blocks[0].type == "paragraph" and not blocks[0].children:
                self._runs(blocks[0].rich_text)  # formatted, on the same line as the name
                self._insert("\n")
            else:
                # Structured Markdown (lists, headings…) shown as a small indented document.
                self._insert("\n")
                self._bullet_offset = 1  # indented, but its lists are still top-level lists
                try:
                    self._blocks([_smaller_headings(b) for b in blocks], 1)
                finally:
                    self._bullet_offset = 0
        if entry.last_edited_time:
            self._insert("Last edited:  ", "prop_name", self._font_tag(self.size))
            self._insert(entry.last_edited_time.strftime("%Y-%m-%d %H:%M UTC") + "\n", self._font_tag(self.size))
        if entry.url:
            self._insert("Open in Notion", "link", self._link_tag(entry.url), self._font_tag(self.size))
            self._insert("\n")
        self._insert("─" * 60 + "\n", "divider")

        if entry.blocks is None:
            self._insert("Loading page content…", "muted", self._font_tag(self.size, italic=True))
        elif not entry.blocks:
            self._insert("This page has no content.", "muted", self._font_tag(self.size, italic=True))
        else:
            self._blocks(entry.blocks, 0)
        self.text.configure(state="disabled")
        self._redraw = lambda: self.render(entry, property_order, interpret_markdown)

    def _blocks(self, blocks: list[Block], level: int) -> None:
        number = 0
        prev = None
        for b in blocks:
            number = number + 1 if (b.type == "numbered_list_item" and prev == "numbered_list_item") else 1
            self._block(b, level, number)
            prev = b.type

    def _block(self, b: Block, level: int, number: int) -> None:
        size = self.size
        indent = self._indent_tag(level)

        if b.type.startswith("heading_"):
            n = int(b.type[-1])
            self._runs(b.rich_text, self._heading_size(n), bold=True, extra=("heading", indent))
            self._insert("\n", indent)
            self._blocks(b.children, level + 1)
            return
        if b.type in ("bulleted_list_item", "numbered_list_item", "to_do", "toggle"):
            if b.type == "bulleted_list_item":
                marker = BULLETS[(level - self._bullet_offset) % len(BULLETS)] + "  "
            elif b.type == "numbered_list_item":
                marker = f"{number}.  "
            elif b.type == "to_do":
                marker = ("☑" if b.checked else "☐") + "  "
            else:
                marker = "▸  "
            hang = self._measure_font.measure(marker)
            tag = self._indent_tag(level, hang)
            self._insert(marker, tag, self._font_tag(size))
            self._runs(b.rich_text, extra=(tag, "strike") if b.type == "to_do" and b.checked else (tag,))
            self._insert("\n", tag)
            self._blocks(b.children, level + 1)
            return
        if b.type == "paragraph":
            self._runs(b.rich_text, extra=(indent,))
            self._insert("\n", indent)
            self._blocks(b.children, level + 1)
            return
        if b.type == "quote":
            self._runs(b.rich_text, extra=("quote", indent))
            self._insert("\n", "quote")
            self._blocks(b.children, level + 1)
            return
        if b.type == "callout":
            if b.icon:
                self._insert(b.icon + "  ", "callout", indent, self._font_tag(size))
            self._runs(b.rich_text, extra=("callout", indent))
            self._insert("\n", "callout")
            self._blocks(b.children, level + 1)
            return
        if b.type in ("code", "equation"):
            code = plain_text(b.rich_text)
            label = f"{b.language}\n" if b.type == "code" and b.language else ""
            if label:
                self._insert(label, "muted", self._font_tag(size - 2), self._indent_tag(level + 1))
            self._insert(code + "\n", "block_code", self._font_tag(size, mono=True))
            return
        if b.type == "divider":
            self._insert("─" * 60 + "\n", "divider", indent)
            return
        if b.type == "table":
            self._table(b, level)
            return
        if b.type == "image" and b.url and "://" not in b.url and Path(b.url).is_file():
            self._local_image(b, level)
            return
        if b.type == "image" and b.url and self.image_loader is not None and self._picture(b, level):
            return
        if b.type in ("image", "file", "bookmark", "embed", "child_page", "child_database"):
            icon = {"image": "🖼", "file": "📎", "bookmark": "🔗", "embed": "🔗",
                    "child_page": "📄", "child_database": "🗃"}[b.type]
            label = plain_text(b.rich_text if b.type.startswith("child_") else b.caption) or b.url or "link"
            self._insert(f"{icon}  ", indent, self._font_tag(size))
            if b.url:
                self._insert(label, "link", self._link_tag(b.url), indent, self._font_tag(size))
            else:
                self._insert(label, indent, self._font_tag(size))
            self._insert("\n", indent)
            return
        if b.rich_text:
            self._runs(b.rich_text, extra=(indent,))
            self._insert("\n", indent)

    def _picture(self, b: Block, level: int) -> bool:
        """A picture from the web or from Notion: shown when downloaded, else "Loading picture…" for now
        (``on_image_ready`` redraws). Returns False to show it as a link instead (it could not be loaded)."""
        from notion_feed_reader.tk_ui.tk_images import photo
        loader = self.image_loader
        data = loader.get(b.url)
        if data is not None:
            width = max(160, min(760, self.text.winfo_width() - 80))
            image = photo(self.text, data, width)
            if image is None:
                return False
            self._images.append(image)
            self.text.image_create("end", image=image, padx=self._indent_left(level), pady=6)
            self._insert("\n")
            if b.caption:
                self._insert(plain_text(b.caption) + "\n", "muted", self._font_tag(self.size - 1, italic=True),
                             self._indent_tag(level))
            return True
        if loader.failed(b.url):
            return False
        self._insert("🖼  Loading picture…\n", "muted", self._indent_tag(level), self._font_tag(self.size))
        loader.request(b.url, lambda: self.on_image_ready and self.on_image_ready())
        return True

    def _local_image(self, b: Block, level: int, max_width: int = 760) -> None:
        """Show an image file (e.g. a screenshot in the guide) in the text, scaled down to fit."""
        image = None
        for attempt in range(3):  # a file just written can be briefly locked (e.g. by a virus scan)
            try:
                data = base64.b64encode(Path(b.url).read_bytes())
                image = tk.PhotoImage(master=self.text, data=data)
                break
            except (OSError, tk.TclError) as exc:
                if attempt == 2:
                    self.image_errors.append(f"{b.url}: {exc}")
                else:
                    time.sleep(0.1)
        if image is None:
            self._insert(f"🖼  {plain_text(b.caption) or b.url}\n", self._indent_tag(level))
            return
        factor = -(-image.width() // max_width)  # ceil division
        if factor > 1:
            image = image.subsample(factor, factor)
        self._images.append(image)  # Tk only shows images that are still referenced
        self.text.image_create("end", image=image, padx=self._indent_left(level), pady=6)
        self._insert("\n")
        if b.caption:
            self._insert(plain_text(b.caption) + "\n", "muted", self._font_tag(self.size - 1, italic=True),
                         self._indent_tag(level))

    def _indent_left(self, level: int) -> int:
        return level * INDENT

    def render_blocks(self, blocks: list[Block]) -> None:
        """Render a whole document (e.g. a change log parsed from Markdown)."""
        self.clear()
        self.text.configure(state="normal")
        self._blocks(blocks, 0)
        self.text.configure(state="disabled")
        self._redraw = lambda: self.render_blocks(blocks)

    def render_sections(self, title: str, sections) -> list[str]:
        """Render a document made of sections (e.g. the guide); returns a text mark per section."""
        self.clear()
        self.text.configure(state="normal")
        self._insert(title + "\n", self._font_tag(self._heading_size(0), bold=True), "heading")
        marks = []
        for n, section in enumerate(sections):
            mark = f"section{n}"
            self.text.mark_set(mark, "end-1c")
            self.text.mark_gravity(mark, "left")
            marks.append(mark)
            self._blocks(section.blocks, 0)
            self._insert("\n")
        self.text.configure(state="disabled")
        self._redraw = lambda: self.render_sections(title, sections)
        return marks

    # ----------------------------------------------------------------- resize
    def _on_resize(self, event) -> None:
        if not (self._has_tables and self._redraw) or abs(event.width - self._drawn_width) < 8:
            return
        if self._resize_job:
            self.text.after_cancel(self._resize_job)
        self._resize_job = self.text.after(150, self._relayout)

    def _relayout(self) -> None:
        self._resize_job = None
        if self._redraw and self.text.winfo_exists():
            top = self.text.yview()[0]
            self._redraw()
            self.text.yview_moveto(top)

    def _columns_available(self, level: int) -> int:
        """How many monospace characters fit on one line at this indent."""
        char = tkfont.Font(family=self.mono, size=self.size - 1).measure("0") or 8
        width = self.text.winfo_width()
        if width <= 50:  # not shown yet: use the widget's requested width
            width = int(self.text.cget("width")) * self._measure_font.measure("0")
        padx = int(self.text.cget("padx"))
        self._drawn_width = self.text.winfo_width()
        return max(30, (width - 2 * padx - self._indent_left(level) - 12) // char)

    def _table(self, b: Block, level: int) -> None:
        """A table as aligned monospace text; long cells wrap inside their column (nothing is cut off)."""
        rows = [[plain_text(c).replace("\n", " ") for c in r] for r in b.rows]
        if not rows:
            return
        self._has_tables = True
        count = max(len(r) for r in rows)
        rows = [r + [""] * (count - len(r)) for r in rows]
        widths = fit_columns([max(len(r[i]) for r in rows) for i in range(count)],
                             self._columns_available(level) - len(TABLE_SEP) * (count - 1))

        mono = self._font_tag(self.size, mono=True)
        bold_mono = self._font_tag(self.size, bold=True, mono=True)
        tag = self._indent_tag(level)
        line_tags = ("table", tag)
        for n, row in enumerate(rows):
            for line in table_row_lines(row, widths):
                self._insert(line + "\n", bold_mono if n == 0 and b.has_header_row else mono, *line_tags)
            if n == 0 and b.has_header_row:
                self._insert("┼".join("─" * (w + (2 if 0 < i < count - 1 else 1))
                                      for i, w in enumerate(widths)) + "\n", mono, "divider", *line_tags)


def fit_columns(natural: list[int], available: int) -> list[int]:
    """Column widths (characters) that fit ``available``: the widest columns give way first."""
    widths = [max(1, w) for w in natural]
    floor = [min(w, MIN_COLUMN) for w in widths]
    while sum(widths) > available:
        i = max(range(len(widths)), key=lambda k: widths[k])
        if widths[i] <= floor[i]:
            break  # cannot shrink further: the line will wrap
        widths[i] -= 1
    return widths


def table_row_lines(row: list[str], widths: list[int]) -> list[str]:
    """One table row as one or more text lines, each cell wrapped to its column width."""
    cells = [textwrap.wrap(c, w, break_long_words=True, break_on_hyphens=False) or [""]
             for c, w in zip(row, widths)]
    height = max(len(c) for c in cells)
    return [TABLE_SEP.join((c[i] if i < len(c) else "").ljust(w) for c, w in zip(cells, widths)).rstrip()
            for i in range(height)]
