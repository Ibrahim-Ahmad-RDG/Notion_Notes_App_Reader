"""Formatted-as-you-type note editor (Tkinter edition).

Tk has no rich-text editing widget, so the note is kept in a tk.Text with tags:

* every line is one block; its kind is a ``blk_<kind>`` tag on the whole line (heading, list item,
  to-do, quote, callout, code, table row, image, divider) and its nesting an ``lvl<n>`` tag;
* bullets, numbers, check boxes and the callout icon are drawn in front of the line as text tagged
  ``marker``: they are never saved, and typing is kept after them;
* inline formatting is ``i_b`` (bold), ``i_i`` (italic), ``i_s`` (strikethrough), ``i_c`` (code) and
  ``href<n>`` (links) on the characters; fonts are combined per run (``f_<size>_<flags>`` tags).

``set_blocks`` loads a note and ``blocks`` reads it back as the app's Block model. Markdown typed by
hand (``## ``, ``- ``, ``1. ``, ``[] ``, ``> ``, ``**bold**``, ``` + Enter, --- + Enter) is formatted as
you type, like the PyQt6 edition.
"""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import font as tkfont
from tkinter import simpledialog, ttk
from typing import Callable, Optional

from notion_feed_reader.markdown_text import parse_markdown
from notion_feed_reader.models import Block, RichText
from notion_feed_reader.tk_ui import theming

LIST_KINDS = ("bullet", "number", "todo", "done")
CONTINUING = LIST_KINDS + ("quote", "callout", "code", "table")  # Enter keeps the kind on the next line
INLINE = ("i_b", "i_i", "i_s", "i_c")
HEADING_STEP = {"h1": 8, "h2": 5, "h3": 2}
DIVIDER_TEXT = "─" * 40
_KIND_TO_TYPE = {"p": "paragraph", "h1": "heading_1", "h2": "heading_2", "h3": "heading_3",
                 "bullet": "bulleted_list_item", "number": "numbered_list_item", "quote": "quote",
                 "callout": "callout"}
_TYPE_TO_KIND = {v: k for k, v in _KIND_TO_TYPE.items()}
_PREFIX = re.compile(r"^(#{1,3}|[-*+]|\d+[.)]|\[[ xX]?\]|[-*] \[[ xX]?\]|>)$")
_INLINE_TYPED = [(re.compile(r"\*\*([^*\n]+)\*\*$"), "i_b"), (re.compile(r"(?<!\*)\*([^*\n]+)\*$"), "i_i"),
                 (re.compile(r"~~([^~\n]+)~~$"), "i_s"), (re.compile(r"`([^`\n]+)`$"), "i_c")]

# (key, label, accelerator) for the toolbar and the right-click menus; "" = separator.
FORMAT_ACTIONS = [("bold", "Bold", "Ctrl+B"), ("italic", "Italic", "Ctrl+I"), ("strike", "Strikethrough", ""),
                  ("code", "Inline code", ""), ("link", "Link…", "Ctrl+K")]
BLOCK_ACTIONS = [("h1", "Heading 1", "Ctrl+1"), ("h2", "Heading 2", "Ctrl+2"), ("h3", "Heading 3", "Ctrl+3"),
                 ("text", "Normal text", "Ctrl+0"), ("", "", ""),
                 ("bullet", "Bulleted list", ""), ("number", "Numbered list", ""), ("todo", "To-do list", ""),
                 ("", "", ""), ("quote", "Quote", ""), ("callout", "Callout", ""), ("codeblock", "Code block", ""),
                 ("table", "Table", ""), ("divider", "Divider", ""), ("image", "Image from computer…", ""),
                 ("image_link", "Image from a link…", "")]
TOOLBAR = [("bold", "B"), ("italic", "I"), ("strike", "S"), ("code", "</>"), ("link", "🔗"), ("", ""),
           ("h1", "H1"), ("h2", "H2"), ("h3", "H3"), ("", ""), ("bullet", "•"), ("number", "1."), ("todo", "☐"),
           ("", ""), ("quote", "❝"), ("callout", "💡"), ("codeblock", "{ }"), ("table", "⊞"), ("divider", "―"),
           ("image", "🖼")]
_INLINE_KEYS = {"bold": "i_b", "italic": "i_i", "strike": "i_s", "code": "i_c"}


class TkRichEditor(ttk.Frame):
    def __init__(self, master, on_change: Optional[Callable[[], None]] = None, font_size: int = 11) -> None:
        super().__init__(master)
        self.on_change = on_change or (lambda: None)
        self.size = font_size
        base = tkfont.nametofont("TkDefaultFont").actual()
        self.family = base["family"]
        self.mono = tkfont.nametofont("TkFixedFont").actual()["family"]
        self.links: dict[str, str] = {}
        self.pending: dict[str, bool] = {}  # inline styles switched on/off for the next typed characters
        self._fonts: set[str] = set()
        self.read_only = False
        self.image_loader = None                 # TkImageLoader, to show pictures in the text
        self._thumbs: list[tk.PhotoImage] = []   # pictures shown must stay referenced
        t = self.text = tk.Text(self, wrap="word", undo=True, padx=2, pady=10, relief="flat", borderwidth=0,
                                highlightthickness=0, spacing1=3, spacing3=3, width=40)
        sb = ttk.Scrollbar(self, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=theming.autohide(sb))
        t.pack(side="left", fill="both", expand=True)
        self._configure_tags()
        t.bind("<KeyPress>", self._on_key)
        t.bind("<Return>", self._on_enter)
        t.bind("<BackSpace>", self._on_backspace)
        t.bind("<Tab>", lambda _e: self._indent(1))
        t.bind("<Shift-Tab>", lambda _e: self._indent(-1))
        t.bind("<<Paste>>", self._on_paste)
        t.bind("<Button-3>", self._menu)
        t.tag_bind("marker", "<Button-1>", self._on_marker_click)
        for key, _label, accel in FORMAT_ACTIONS + BLOCK_ACTIONS:
            if accel:
                t.bind(f"<Control-Key-{accel.split('+')[-1].lower()}>", lambda _e, k=key: self.apply(k) or "break")

    # ------------------------------------------------------------------ look
    def _configure_tags(self) -> None:
        th = theming.current()
        t = self.text
        t.configure(background=th.surface, foreground=th.text, insertbackground=th.text,
                    selectbackground=th.accent, selectforeground=th.accent_text,
                    highlightbackground=th.border, highlightcolor=th.accent)
        t.tag_configure("marker", foreground=th.muted)
        t.tag_configure("blk_quote", lmargin1=18, lmargin2=18, foreground=th.muted)
        t.tag_configure("blk_callout", lmargin1=10, lmargin2=10, background=th.callout_bg)
        t.tag_configure("blk_code", lmargin1=18, lmargin2=18, background=th.code_bg)
        t.tag_configure("blk_table", background=th.code_bg)
        t.tag_configure("blk_divider", foreground=th.border, justify="center")
        t.tag_configure("img_url", elide=True)  # an image line's link, hidden while its picture shows
        t.tag_configure("blk_image", foreground=th.link)
        t.tag_configure("i_c", background=th.code_bg)
        t.tag_configure("i_s", overstrike=True)
        t.tag_configure("link", foreground=th.link, underline=True)
        t.tag_configure("blk_h1", spacing1=10)
        t.tag_configure("blk_h2", spacing1=8)
        for level in range(1, 6):
            t.tag_configure(f"lvl{level}", lmargin1=level * 22, lmargin2=level * 22 + 16)
        t.tag_raise("marker")

    def apply_theme(self) -> None:
        self._configure_tags()

    def _font_tag(self, size: int, bold: bool, italic: bool, mono: bool) -> str:
        name = f"f_{size}_{int(bold)}{int(italic)}{int(mono)}"
        if name not in self._fonts:
            style = " ".join(s for s, on in (("bold", bold), ("italic", italic)) if on)
            family = self.mono if mono else self.family
            self.text.tag_configure(name, font=(family, size - (1 if mono else 0), style) if style
                                    else (family, size - (1 if mono else 0)))
            self._fonts.add(name)
        return name

    def _restyle(self, start: str = "1.0", end: str = "end") -> None:
        """Give every run in the range the font its block and inline tags call for."""
        t = self.text
        for name in self._fonts:
            t.tag_remove(name, start, end)
        index = t.index(start)
        stop = t.index(end)
        while t.compare(index, "<", stop):
            nxt = t.index(f"{index} +1c")
            tags = set(t.tag_names(index))
            kind = next((n[4:] for n in tags if n.startswith("blk_")), "p")
            size = self.size + HEADING_STEP.get(kind, 0)
            bold = "i_b" in tags or kind in HEADING_STEP
            italic = "i_i" in tags
            mono = "i_c" in tags or kind in ("code", "table")
            # extend over characters with the same tags (a run)
            run_end = nxt
            while t.compare(run_end, "<", stop) and set(t.tag_names(run_end)) - self._fonts == tags - self._fonts:
                run_end = t.index(f"{run_end} +1c")
            t.tag_add(self._font_tag(size, bold, italic, mono), index, run_end)
            index = run_end

    # ------------------------------------------------------------- lines
    def _line_kind(self, line: int) -> str:
        tags = self.text.tag_names(f"{line}.0")
        return next((n[4:] for n in tags if n.startswith("blk_")), "p")

    def _line_level(self, line: int) -> int:
        tags = self.text.tag_names(f"{line}.0")
        return next((int(n[3:]) for n in tags if n.startswith("lvl")), 0)

    def _marker_end(self, line: int) -> str:
        rng = self.text.tag_nextrange("marker", f"{line}.0", f"{line}.end")
        return rng[1] if rng and self.text.compare(rng[0], "==", f"{line}.0") else f"{line}.0"

    def _marker_text(self, kind: str, line: int) -> str:
        if kind == "bullet":
            return "•  "
        if kind == "number":
            return f"{self._number_for(line)}.  "
        if kind == "todo":
            return "☐  "
        if kind == "done":
            return "☑  "
        if kind == "callout":
            return "💡  "
        if kind == "image":
            return "🖼  "
        return ""

    def _number_for(self, line: int) -> int:
        n, level = 1, self._line_level(line)
        prev = line - 1
        while prev >= 1:
            kind, plevel = self._line_kind(prev), self._line_level(prev)
            if plevel > level and kind in LIST_KINDS:
                prev -= 1
                continue
            if kind != "number" or plevel != level:
                break
            n += 1
            prev -= 1
        return n

    def _renumber(self) -> None:
        last = int(self.text.index("end-1c").split(".")[0])
        for line in range(1, last + 1):
            if self._line_kind(line) == "number":
                self._set_marker(line, "number")

    def _set_marker(self, line: int, kind: str) -> None:
        t = self.text
        tags = tuple(n for n in t.tag_names(f"{line}.0") if n.startswith(("blk_", "lvl", "lang:")))
        end = self._marker_end(line)
        if t.compare(end, ">", f"{line}.0"):
            t.delete(f"{line}.0", end)
        marker = self._marker_text(kind, line)
        if marker:
            t.insert(f"{line}.0", marker, ("marker",) + tags)

    def set_line_kind(self, line: int, kind: str, level: Optional[int] = None, lang: str = "") -> None:
        """Turn a line into another kind of block (keeping its text)."""
        t = self.text
        start, end = f"{line}.0", f"{line}.0 lineend +1c"
        level = self._line_level(line) if level is None else level
        line_end = t.index(f"{line}.0 lineend")
        for name in list(t.tag_names()):
            if name.startswith(("blk_", "lvl", "lang:")):
                t.tag_remove(name, start, end)
        if kind != "p":
            t.tag_add(f"blk_{kind}", start, end)
        if level and kind in LIST_KINDS:
            t.tag_add(f"lvl{min(level, 5)}", start, end)
        if lang and kind == "code":
            t.tag_add(f"lang:{lang}", start, end)
        if kind == "divider":
            t.delete(f"{line}.0", line_end)
            t.insert(f"{line}.0", DIVIDER_TEXT, ("marker", "blk_divider"))
        else:
            self._set_marker(line, kind)
        self._renumber()
        self._restyle(f"{line}.0", f"{line}.0 lineend +1c")
        self._changed()

    def _insert_line(self, kind: str, runs: list[RichText], level: int = 0, lang: str = "", url: str = "") -> None:
        """Append one block line at the end of the text (used when loading a note)."""
        t = self.text
        if self._lines_loaded:  # every block after the first starts a new line
            t.insert("end-1c", "\n")
        self._lines_loaded += 1
        line = int(t.index("end-1c").split(".")[0])
        line_tags = ([f"blk_{kind}"] if kind != "p" else []) + ([f"lvl{min(level, 5)}"] if level else []) + \
            ([f"lang:{lang}"] if lang else [])
        if kind == "divider":
            t.insert("end-1c", DIVIDER_TEXT, tuple(line_tags) + ("marker",))
        else:
            marker = self._marker_text(kind, line)
            if marker:
                t.insert("end-1c", marker, tuple(line_tags) + ("marker",))
            if kind == "image":
                t.insert("end-1c", url, tuple(line_tags))
            for run in runs:
                tags = list(line_tags) + [k for k, on in (("i_b", run.bold), ("i_i", run.italic),
                                                          ("i_s", run.strike), ("i_c", run.code)) if on]
                if run.href:
                    tags += [self._link_tag(run.href), "link"]
                t.insert("end-1c", run.text.replace("\n", " "), tuple(tags))
        for name in line_tags:  # the line's newline belongs to the line too
            t.tag_add(name, f"{line}.0", f"{line}.0 lineend +1c")

    def _link_tag(self, url: str) -> str:
        name = f"href{len(self.links)}"
        self.links[name] = url
        return name

    # ------------------------------------------------------------- load / save
    def set_blocks(self, blocks: list[Block]) -> None:
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        self.links.clear()
        self._lines_loaded = 0

        def add(items: list[Block], level: int) -> None:
            for b in items:
                if b.type in ("bulleted_list_item", "numbered_list_item", "to_do"):
                    kind = {"bulleted_list_item": "bullet", "numbered_list_item": "number"}.get(
                        b.type, "done" if b.checked else "todo")
                    self._insert_line(kind, b.rich_text, level)
                    add(b.children, level + 1)
                elif b.type == "code":
                    for code_line in "".join(r.text for r in b.rich_text).split("\n"):
                        self._insert_line("code", [RichText(code_line)], lang=b.language.replace(" ", "_"))
                elif b.type == "table":
                    from notion_feed_reader.export.markdown import block_to_md
                    for row in (block_to_md(b) or "").splitlines():
                        self._insert_line("table", [RichText(row)])
                elif b.type == "divider":
                    self._insert_line("divider", [])
                elif b.type == "image":
                    self._insert_line("image", [], url=b.url)
                elif b.type in _TYPE_TO_KIND:
                    self._insert_line(_TYPE_TO_KIND[b.type], b.rich_text)
                    add(b.children, level + 1 if b.type.endswith("list_item") else level)
                elif b.rich_text:
                    self._insert_line("p", b.rich_text)
        add(blocks, 0)
        self._renumber()
        self._restyle()
        self._show_pictures()
        t.edit_reset()
        t.edit_modified(False)
        t.configure(state="disabled" if self.read_only else "normal")

    # ------------------------------------------------------------- pictures
    def _show_pictures(self) -> None:
        """Show each image line's picture after its link (the link is hidden once the picture shows)."""
        if self.image_loader is None:
            return
        t = self.text
        last = int(t.index("end-1c").split(".")[0])
        for line in range(1, last + 1):
            if self._line_kind(line) == "image" and not t.dump(f"{line}.0", f"{line}.end", image=True):
                self._show_picture(line)

    def _show_picture(self, line: int) -> None:
        from notion_feed_reader.tk_ui.tk_images import photo
        t = self.text
        url = self._plain(line).strip()
        if not url:
            return
        data = self.image_loader.get(url)
        if data is None:
            if not self.image_loader.failed(url):
                self.image_loader.request(url, self._show_pictures)
            return
        image = photo(t, data, max(160, min(480, t.winfo_width() - 60)))
        if image is None:
            return
        self._thumbs.append(image)
        state = str(t.cget("state"))
        t.configure(state="normal")
        t.tag_add("img_url", self._marker_end(line), f"{line}.end")
        t.image_create(f"{line}.end", image=image, pady=4)
        t.configure(state=state)

    def set_markdown(self, markdown: str) -> None:
        self.set_blocks(parse_markdown(markdown))

    def blocks(self) -> list[Block]:
        t = self.text
        out: list[Block] = []
        stack: list[tuple[int, Block]] = []
        last = int(t.index("end-1c").split(".")[0])
        line = 1
        while line <= last:
            kind, level = self._line_kind(line), self._line_level(line)
            if kind == "code":
                lang = next((n[5:].replace("_", " ") for n in t.tag_names(f"{line}.0") if n.startswith("lang:")), "")
                lines = []
                while line <= last and self._line_kind(line) == "code":
                    lines.append(self._plain(line))
                    line += 1
                out.append(Block(type="code", rich_text=[RichText("\n".join(lines))], language=lang))
                stack = []
                continue
            if kind == "table":
                rows = []
                while line <= last and self._line_kind(line) == "table":
                    rows.append(self._plain(line))
                    line += 1
                out.extend(b for b in parse_markdown("\n".join(rows)) if b.type == "table")
                stack = []
                continue
            if kind == "divider":
                out.append(Block(type="divider"))
            elif kind == "image":
                url = self._plain(line).strip()
                if url:
                    out.append(Block(type="image", url=url))
            elif kind in LIST_KINDS:
                runs = self._runs(line)
                item = Block(type={"bullet": "bulleted_list_item", "number": "numbered_list_item"}.get(kind, "to_do"),
                             rich_text=runs, checked=kind == "done")
                while stack and stack[-1][0] >= level:
                    stack.pop()
                (stack[-1][1].children if stack else out).append(item)
                stack.append((level, item))
                line += 1
                continue
            else:
                runs = self._runs(line)
                if "".join(r.text for r in runs).strip():
                    block = Block(type=_KIND_TO_TYPE.get(kind, "paragraph"), rich_text=runs)
                    if kind == "callout":
                        block.icon = "💡"
                    out.append(block)
            stack = []
            line += 1
        return out

    def _plain(self, line: int) -> str:
        return self.text.get(self._marker_end(line), f"{line}.end")

    def _runs(self, line: int) -> list[RichText]:
        t = self.text
        runs: list[RichText] = []
        index = self._marker_end(line)
        end = t.index(f"{line}.end")
        while t.compare(index, "<", end):
            tags = set(t.tag_names(index))
            run_end = t.index(f"{index} +1c")
            while t.compare(run_end, "<", end) and set(t.tag_names(run_end)) == tags:
                run_end = t.index(f"{run_end} +1c")
            href = next((self.links.get(n) for n in tags if n.startswith("href")), None)
            run = RichText(t.get(index, run_end), bold="i_b" in tags, italic="i_i" in tags, strike="i_s" in tags,
                           code="i_c" in tags, href=href)
            if runs and (runs[-1].bold, runs[-1].italic, runs[-1].strike, runs[-1].code, runs[-1].href) == \
                    (run.bold, run.italic, run.strike, run.code, run.href):
                runs[-1].text += run.text
            else:
                runs.append(run)
            index = run_end
        return runs

    def set_read_only(self, on: bool) -> None:
        self.read_only = on
        self.text.configure(state="disabled" if on else "normal")

    def clear(self) -> None:
        self.set_blocks([])

    # ------------------------------------------------------------- editing
    def _changed(self) -> None:
        self.on_change()

    def _current_line(self) -> int:
        return int(self.text.index("insert").split(".")[0])

    def _keep_after_marker(self) -> None:
        line = self._current_line()
        end = self._marker_end(line)
        if self.text.compare("insert", "<", end):
            self.text.mark_set("insert", end)

    def _typing_tags(self) -> tuple[str, ...]:
        t = self.text
        line = self._current_line()
        line_tags = [n for n in t.tag_names(f"{line}.0") if n.startswith(("blk_", "lvl", "lang:"))]
        before = t.tag_names("insert -1c") if t.compare("insert", ">", self._marker_end(line)) else ()
        inline = {n for n in before if n in INLINE}
        for tag, on in self.pending.items():
            inline.add(tag) if on else inline.discard(tag)
        return tuple(line_tags) + tuple(sorted(inline))

    def _on_key(self, event):
        if self.read_only:
            return None
        if event.state & 0x4 or not event.char or event.keysym in ("Return", "BackSpace", "Tab", "Escape", "Delete"):
            return None  # shortcuts, navigation and keys handled elsewhere
        if not event.char.isprintable():
            return None
        t = self.text
        if t.tag_ranges("sel"):
            t.delete("sel.first", "sel.last")
        self._keep_after_marker()
        line = self._current_line()
        if self._line_kind(line) == "divider":
            return "break"
        if event.char == " " and self._expand_prefix(line):
            return "break"
        t.insert("insert", event.char, self._typing_tags())
        self._restyle(f"{line}.0", f"{line}.0 lineend +1c")
        if event.char in "*~`":
            self._expand_inline(line)
        t.see("insert")
        self._changed()
        return "break"

    def _expand_prefix(self, line: int) -> bool:
        t = self.text
        typed = t.get(self._marker_end(line), "insert")
        if not _PREFIX.match(typed) or self._line_kind(line) in ("code", "table", "h1", "h2", "h3"):
            return False
        t.delete(self._marker_end(line), "insert")
        if typed.startswith("#"):
            kind = f"h{len(typed)}"
        elif "[" in typed:
            kind = "done" if "x" in typed.lower() else "todo"
        elif typed[0].isdigit():
            kind = "number"
        elif typed == ">":
            kind = "quote"
        else:
            kind = "bullet"
        self.set_line_kind(line, kind)
        t.mark_set("insert", self._marker_end(line))
        return True

    def _expand_inline(self, line: int) -> None:
        t = self.text
        if self._line_kind(line) == "code":
            return
        start = self._marker_end(line)
        before = t.get(start, "insert")
        for pattern, tag in _INLINE_TYPED:
            m = pattern.search(before)
            if not m:
                continue
            begin = t.index(f"insert -{len(m.group(0))}c")
            t.delete(begin, "insert")
            tags = self._typing_tags()
            t.insert(begin, m.group(1), tuple(n for n in tags if n not in INLINE) + (tag,))
            self.pending = {tag: False}  # carry on typing without the style
            self._restyle(f"{line}.0", f"{line}.0 lineend +1c")
            return

    def _on_enter(self, _event):
        if self.read_only:
            return "break"
        t = self.text
        if t.tag_ranges("sel"):
            t.delete("sel.first", "sel.last")
        line = self._current_line()
        kind, level = self._line_kind(line), self._line_level(line)
        content = self._plain(line)
        if kind == "p" and content.strip() == "```":
            t.delete(self._marker_end(line), f"{line}.end")
            self.set_line_kind(line, "code")
            return "break"
        if kind == "p" and content.strip() in ("---", "***"):
            self.set_line_kind(line, "divider")
            t.insert(f"{line}.end", "\n")
            self.set_line_kind(line + 1, "p", level=0)
            t.mark_set("insert", f"{line + 1}.0")
            return "break"
        if not content.strip() and kind in LIST_KINDS + ("quote", "callout"):
            self.set_line_kind(line, "p", level=0)  # Enter on an empty item ends the list
            return "break"
        if kind == "code" and not content and line > 1 and self._line_kind(line - 1) == "code" \
                and not self._plain(line - 1):
            self.set_line_kind(line, "p")  # two empty lines end a code block
            return "break"
        self._keep_after_marker()
        t.insert("insert", "\n")
        new_kind = ("todo" if kind == "done" else kind) if kind in CONTINUING else "p"
        lang = next((n[5:] for n in t.tag_names(f"{line}.0") if n.startswith("lang:")), "")
        self.set_line_kind(line, kind, level=level, lang=lang)
        self.set_line_kind(line + 1, new_kind, level=level if new_kind in LIST_KINDS else 0, lang=lang)
        for name in INLINE:
            t.tag_remove(name, f"{line + 1}.0", f"{line + 1}.0 lineend")
        t.mark_set("insert", self._marker_end(line + 1) if not t.get(self._marker_end(line + 1), f"{line + 1}.end")
                   else self._marker_end(line + 1))
        t.see("insert")
        return "break"

    def _on_backspace(self, _event):
        if self.read_only:
            return "break"
        t = self.text
        if t.tag_ranges("sel"):
            return None
        line = self._current_line()
        kind = self._line_kind(line)
        if kind != "p" and t.compare("insert", "<=", self._marker_end(line)):
            self.set_line_kind(line, "p", level=0)  # at the start of a list item, quote...: back to text
            t.mark_set("insert", self._marker_end(line))
            return "break"
        if kind == "divider":
            t.delete(f"{line}.0", f"{line}.0 lineend +1c")
            self._changed()
            return "break"
        self.after_idle(self._changed)
        return None

    def _indent(self, step: int):
        line = self._current_line()
        kind = self._line_kind(line)
        if kind not in LIST_KINDS:
            return None if step > 0 and kind == "code" else "break"
        self.set_line_kind(line, kind, level=max(0, min(5, self._line_level(line) + step)))
        return "break"

    def _on_marker_click(self, event):
        index = self.text.index(f"@{event.x},{event.y}")
        line = int(index.split(".")[0])
        kind = self._line_kind(line)
        if kind in ("todo", "done") and not self.read_only:
            self.set_line_kind(line, "done" if kind == "todo" else "todo")
            return "break"
        return None

    def _on_paste(self, _event):
        if self.read_only:
            return "break"
        try:
            text = self.clipboard_get()
        except tk.TclError:
            return "break"
        t = self.text
        if t.tag_ranges("sel"):
            t.delete("sel.first", "sel.last")
        self._keep_after_marker()
        line = self._current_line()
        parts = text.replace("\r\n", "\n").split("\n")
        t.insert("insert", parts[0], self._typing_tags())
        for part in parts[1:]:
            t.insert("insert", "\n")
            here = self._current_line()
            self.set_line_kind(here, "p", level=0)
            t.mark_set("insert", f"{here}.end")
            t.insert("insert", part)
        self._restyle(f"{line}.0", "insert lineend +1c")
        self._changed()
        return "break"

    # ------------------------------------------------------------- actions
    def apply(self, key: str, url: str = "") -> None:
        """A toolbar or menu action, at the cursor or on the selected lines / text."""
        if self.read_only:
            return
        t = self.text
        t.focus_set()
        if key in _INLINE_KEYS:
            tag = _INLINE_KEYS[key]
            if t.tag_ranges("sel"):
                start, end = t.index("sel.first"), t.index("sel.last")
                ranges = t.tag_ranges(tag)
                fully = bool(ranges) and all(tag in t.tag_names(f"{start} +{i}c")
                                             for i in range(len(t.get(start, end))))
                (t.tag_remove if fully else t.tag_add)(tag, start, end)
                self._restyle(f"{start} linestart", f"{end} lineend +1c")
            else:
                self.pending[tag] = not (tag in t.tag_names("insert -1c") if self.pending.get(tag) is None
                                         else self.pending[tag])
            self._changed()
            return
        if key == "link":
            if not url:
                url = simpledialog.askstring("Link", "Link address (https://…):", initialvalue="https://", parent=self)
            if not url or url.strip() == "https://":
                return
            name = self._link_tag(url.strip())
            if t.tag_ranges("sel"):
                t.tag_add(name, "sel.first", "sel.last")
                t.tag_add("link", "sel.first", "sel.last")
            else:
                self._keep_after_marker()
                t.insert("insert", url.strip(), self._typing_tags() + (name, "link"))
            self._changed()
            return
        lines = self._selected_lines()
        if key in ("h1", "h2", "h3", "text", "bullet", "number", "todo", "quote", "callout", "codeblock"):
            kind = {"text": "p", "codeblock": "code"}.get(key, key)
            if all(self._line_kind(n) == kind for n in lines) and kind != "p":
                kind = "p"  # the same button again: back to normal text
            for n in lines:
                self.set_line_kind(n, kind, level=0 if kind not in LIST_KINDS else None)
            return
        line = lines[-1]
        t.insert(f"{line}.end", "\n")
        new = line + 1
        self.set_line_kind(new, "p", level=0)
        if key == "divider":  # a divider, then a fresh line to carry on typing
            self.set_line_kind(new, "divider")
            t.insert(f"{new}.end", "\n")
            self.set_line_kind(new + 1, "p", level=0)
            t.mark_set("insert", f"{new + 1}.0")
            self._changed()
            return
        elif key in ("image", "image_link"):
            if not url and key == "image":
                from tkinter import filedialog
                url = filedialog.askopenfilename(parent=self, title="Add a picture", filetypes=[
                    ("Images", "*.png *.jpg *.jpeg *.gif *.webp *.bmp"), ("All files", "*.*")])
            elif not url:
                url = simpledialog.askstring("Image", "Link to the image (https://…):", parent=self)
            if not url:
                t.delete(f"{line}.end", f"{new}.0 lineend")
                return
            self.set_line_kind(new, "image")
            t.insert(f"{new}.end", url.strip(), (f"blk_image",))
            self._show_pictures()
        elif key == "table":
            rows = ["| Column 1 | Column 2 |", "| --- | --- |", "| Cell | Cell |"]
            for n, row in enumerate(rows):
                if n:
                    t.insert(f"{new + n - 1}.end", "\n")
                self.set_line_kind(new + n, "table")
                t.insert(f"{new + n}.end", row, ("blk_table",))
            self._restyle(f"{new}.0", f"{new + 2}.0 lineend +1c")
        t.mark_set("insert", f"{new}.end")
        self._changed()

    def _selected_lines(self) -> list[int]:
        t = self.text
        if t.tag_ranges("sel"):
            first = int(t.index("sel.first").split(".")[0])
            last = int(t.index("sel.last").split(".")[0])
            if t.index("sel.last").endswith(".0") and last > first:
                last -= 1
            return list(range(first, last + 1))
        return [self._current_line()]

    def _menu(self, event):
        from notion_feed_reader.tk_ui import edit_menu
        menu = tk.Menu(self, tearoff=False)
        for label, enabled, command in edit_menu.actions(self.text):
            if not label:
                menu.add_separator()
            else:
                menu.add_command(label=label, command=command, state="normal" if enabled else "disabled")
        if not self.read_only:
            fmt = tk.Menu(menu, tearoff=False)
            for key, label, accel in FORMAT_ACTIONS:
                fmt.add_command(label=label, accelerator=accel, command=lambda k=key: self.apply(k))
            insert = tk.Menu(menu, tearoff=False)
            for key, label, accel in BLOCK_ACTIONS:
                if not key:
                    insert.add_separator()
                else:
                    insert.add_command(label=label, accelerator=accel, command=lambda k=key: self.apply(k))
            menu.add_separator()
            menu.add_cascade(label="Format", menu=fmt)
            menu.add_cascade(label="Insert", menu=insert)
        theming.style_menu(menu).tk_popup(event.x_root, event.y_root)
        return "break"
