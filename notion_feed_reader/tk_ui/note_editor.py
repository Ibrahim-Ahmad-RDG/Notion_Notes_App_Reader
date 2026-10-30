"""The note editor panel (Tkinter edition): title, fields, formatting toolbar and the note text."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable, Optional

from notion_feed_reader.models import Entry, Feed
from notion_feed_reader.notes import (BLOCK_NAMES, NoteDraft, choices_for, copy_draft, draft_from_entry,
                                      editable_fields, field_kind, keep_image_captions, unsupported_blocks)
from notion_feed_reader.tk_ui.rich_editor import BLOCK_ACTIONS, FORMAT_ACTIONS, TOOLBAR, TkRichEditor


# Formatting buttons drawn as line icons (B, I, S and H1-H3 stay as letters).
TOOLBAR_ICONS = {"code": "code", "link": "link", "bullet": "bullet", "number": "number", "todo": "todo",
                 "quote": "quote", "callout": "callout", "codeblock": "codeblock", "table": "table",
                 "divider": "divider", "image": "image"}


class NoteEditorPanel(ttk.Frame):
    def __init__(self, master, on_save: Callable[[NoteDraft], None], on_cancel: Callable[[], None],
                 font_size: int = 11, icons=None, image_loader=None) -> None:
        super().__init__(master, style="Surface.TFrame")
        self.on_save, self.on_cancel = on_save, on_cancel
        self.feed: Optional[Feed] = None
        self.entry: Optional[Entry] = None
        self.dirty = False
        self.content_editable = True
        self._loading = False
        self.field_vars: dict[str, tk.Variable] = {}

        footer = ttk.Frame(self, padding=(20, 10, 14, 10), style="Footer.TFrame")
        footer.pack(side="bottom", fill="x")
        ttk.Separator(self, orient="horizontal").pack(side="bottom", fill="x")
        self.unsaved = ttk.Label(footer, text="", style="Footer.TLabel")
        self.unsaved.pack(side="left")
        self.save_btn = ttk.Button(footer, text="Save to Notion", command=self._save, default="active",
                                   style="Accent.TButton")
        self.save_btn.pack(side="right")
        self.cancel_btn = ttk.Button(footer, text="Cancel", command=lambda: self.on_cancel())
        self.cancel_btn.pack(side="right", padx=6)
        self.toolbar = ttk.Frame(self, padding=(14, 6), style="Surface.TFrame")
        self.toolbar.pack(side="top", fill="x")
        ttk.Separator(self, orient="horizontal").pack(side="top", fill="x")
        body = ttk.Frame(self, padding=(24, 12, 24, 0), style="Surface.TFrame")
        body.pack(fill="both", expand=True)

        top = ttk.Frame(body, style="Surface.TFrame")
        top.pack(fill="x")
        self.context = ttk.Label(top, text="", style="Surface.TLabel")
        self.context.pack(side="left")

        base = tkfont.nametofont("TkDefaultFont").actual()
        self.title_var = tk.StringVar()
        self.title = ttk.Entry(body, textvariable=self.title_var, font=(base["family"], 20, "bold"),
                               style="Title.TEntry")
        self.title.pack(fill="x", pady=(6, 0))
        ttk.Separator(body, orient="horizontal").pack(fill="x", pady=(0, 8))
        self.title_var.trace_add("write", lambda *_: self._changed())

        self.fields_open = tk.BooleanVar(value=True)
        self.fields_btn = ttk.Checkbutton(body, text="Fields", variable=self.fields_open, style="Surface.Toolbutton",
                                          command=self._toggle_fields)
        self.fields_btn.pack(anchor="w")
        self.fields_box = ttk.Frame(body, style="Surface.TFrame")
        self.fields_box.pack(fill="x", pady=(2, 4))
        labels = {k: label for k, label, _ in FORMAT_ACTIONS + BLOCK_ACTIONS if k}
        self.toolbar_buttons: dict[str, ttk.Button] = {}
        self._toolbar_items: list[tk.Widget] = []
        for key, symbol in TOOLBAR:
            if not key:
                self._toolbar_items.append(ttk.Separator(self.toolbar, orient="vertical"))
                continue
            b = ttk.Button(self.toolbar, text=symbol, style="Surface.Toolbutton",
                           command=lambda k=key: self.text.apply(k))
            if icons is not None and key in TOOLBAR_ICONS:  # a drawn icon instead of a symbol character
                b.configure(text="")
                icons.bind(b, TOOLBAR_ICONS[key])
                b.configure(compound="image", width=0)  # as wide as the icon
            _tooltip(b, labels.get(key, key))
            self.toolbar_buttons[key] = b
            self._toolbar_items.append(b)
        self._toolbar_width = 0
        self._toolbar_rows: list[ttk.Frame] = []
        self.toolbar.bind("<Configure>", self._wrap_toolbar)
        self._wrap_toolbar()

        self.banner = ttk.Label(body, text="", style="Surface.TLabel", wraplength=600, justify="left")
        self.text = TkRichEditor(body, on_change=self._changed, font_size=font_size)
        self.text.image_loader = image_loader
        self.text.pack(fill="both", expand=True, pady=(4, 0))
        self.bind_all_keys()

    def bind_all_keys(self) -> None:
        for widget in (self.title, self.text.text):
            widget.bind("<Control-s>", lambda _e: self._save() or "break")
            widget.bind("<Escape>", lambda _e: self.on_cancel() or "break")

    # ----------------------------------------------------------------- setup
    def start_new(self, feed: Feed) -> None:
        self._start(feed, None, NoteDraft("", {}, ""))
        self.context.configure(text=f"New note in {feed.title}")
        self.title.focus_set()

    def start_edit(self, feed: Feed, entry: Entry) -> None:
        draft = draft_from_entry(feed, entry)
        self._start(feed, entry, draft)
        self.context.configure(text=f"Editing in {feed.title}")
        if not draft.content_editable:
            kinds = ", ".join(BLOCK_NAMES.get(k, k) for k in unsupported_blocks(entry.blocks))
            self.banner.configure(text=f"This note's page contains {kinds}, which the editor cannot keep. You can "
                                       "change its title and fields here; edit its page content in Notion.")
            self.banner.pack(fill="x", before=self.text)
        self.text.text.focus_set()

    def start_copy(self, feed: Feed, entry: Entry) -> None:
        """A new note holding a copy of ``entry`` (fields and page content), saved as a new note."""
        draft = copy_draft(feed, entry)
        self._start(feed, None, draft, blocks=entry.blocks if draft.content_editable else None)
        self.context.configure(text=f"Copy of a note in {feed.title}")
        if not draft.content_editable:
            kinds = ", ".join(BLOCK_NAMES.get(k, k) for k in unsupported_blocks(entry.blocks))
            self.banner.configure(text=f"The original's page contains {kinds}, which cannot be copied here: the "
                                       "copy gets its title and fields, and you can write new page content.")
            self.banner.pack(fill="x", before=self.text)
        self.dirty = True  # a copy is unsaved until you press Save
        self.title.focus_set()
        self.title.select_range(0, "end")

    def _start(self, feed: Feed, entry: Optional[Entry], draft: NoteDraft,
               blocks: Optional[list] = None) -> None:
        self._loading = True
        self.feed, self.entry = feed, entry
        self.title_var.set(draft.title)
        self._build_fields(feed, draft)
        self.banner.pack_forget()
        editable = draft.content_editable or entry is None  # a new note (or copy) can always get content
        self.content_editable = editable
        self.original_blocks = entry.blocks if entry is not None else blocks  # picture captions
        self.text.set_read_only(False)
        if entry is not None:
            self.text.set_blocks((entry.blocks or []) if draft.content_editable else [])
        else:
            self.text.set_blocks(blocks or [])
        self.text.set_read_only(not editable)
        for b in self.toolbar_buttons.values():
            b.state(["!disabled"] if editable else ["disabled"])
        self.set_busy(False)
        self._loading = False
        self.dirty = False
        self.unsaved.configure(text="")

    def _build_fields(self, feed: Feed, draft: NoteDraft) -> None:
        for child in self.fields_box.winfo_children():
            child.destroy()
        self.field_vars.clear()
        names = editable_fields(feed) if feed.kind == "database" else []
        for row, name in enumerate(names):
            kind, value = field_kind(feed, name), draft.fields.get(name, "")
            ttk.Label(self.fields_box, text=name, style="Surface.TLabel").grid(row=row, column=0, sticky="w",
                                                                              padx=(0, 12), pady=2)
            if kind == "checkbox":
                var: tk.Variable = tk.BooleanVar(value=value == "Yes")
                ttk.Checkbutton(self.fields_box, variable=var, style="Surface.TCheckbutton").grid(
                    row=row, column=1, sticky="w")
            elif kind == "choice":
                var = tk.StringVar(value=value)
                ttk.Combobox(self.fields_box, textvariable=var, state="readonly",
                             values=[""] + choices_for(feed, name)).grid(row=row, column=1, sticky="ew", pady=2)
            else:
                var = tk.StringVar(value=value)
                entry = ttk.Entry(self.fields_box, textvariable=var)
                entry.grid(row=row, column=1, sticky="ew", pady=2)
                hint = {"date": "YYYY-MM-DD", "choices": "comma-separated: " + ", ".join(choices_for(feed, name)[:6])}
                if kind in hint:
                    ttk.Label(self.fields_box, text=hint[kind], style="Surface.TLabel").grid(row=row, column=2,
                                                                                        sticky="w", padx=6)
            var.trace_add("write", lambda *_: self._changed())
            self.field_vars[name] = var
        self.fields_box.columnconfigure(1, weight=1)
        if names:
            self.fields_btn.pack(anchor="w", before=self.fields_box)
            self._toggle_fields()
        else:
            self.fields_btn.pack_forget()
            self.fields_box.pack_forget()

    def _wrap_toolbar(self, event=None) -> None:
        """Lay the toolbar buttons out in as many rows as the panel's width needs."""
        width = event.width if event else self.toolbar.winfo_width()
        if width == self._toolbar_width and event is not None:
            return
        self._toolbar_width = width
        width = width - 36 if width > 50 else 10_000  # not shown yet: one row; 36 = side padding and a margin
        # Each row is its own frame, so a button's width never stretches the buttons below it.
        for row_frame in self._toolbar_rows:
            row_frame.pack_forget()
        for item in self._toolbar_items:
            item.pack_forget()
        rows: list[list[tk.Widget]] = [[]]
        used = 0
        for item in self._toolbar_items:
            sep = isinstance(item, ttk.Separator)
            w = item.winfo_reqwidth() + (9 if sep else 0)
            if rows[-1] and used + w > width:
                rows.append([])
                used = 0
            if sep and not rows[-1]:
                continue  # no separator at the start of a row
            rows[-1].append(item)
            used += w
        while len(self._toolbar_rows) < len(rows):
            self._toolbar_rows.append(ttk.Frame(self.toolbar, style="Surface.TFrame"))
        for row_frame, items in zip(self._toolbar_rows, rows):
            row_frame.pack(fill="x", anchor="w")
            if items and isinstance(items[-1], ttk.Separator):
                items = items[:-1]  # nor at the end of one
            for item in items:
                if isinstance(item, ttk.Separator):
                    item.pack(in_=row_frame, side="left", fill="y", padx=4, pady=3)
                else:
                    item.pack(in_=row_frame, side="left")
                item.lift(row_frame)  # the row frames were made later, so they would cover the buttons

    # --------------------------------------------------------------- state
    def draft(self) -> NoteDraft:
        fields = {}
        for name, var in self.field_vars.items():
            value = var.get()
            fields[name] = ("Yes" if value else "No") if isinstance(var, tk.BooleanVar) else str(value)
        return NoteDraft(self.title_var.get(), fields, "", content_editable=self.content_editable,
                         prepared_blocks=keep_image_captions(self.text.blocks(), self.original_blocks)
                         if self.content_editable else [])

    def set_busy(self, busy: bool) -> None:
        self.save_btn.configure(text="Saving…" if busy else "Save to Notion")
        for b in (self.save_btn, self.cancel_btn):
            b.state(["disabled"] if busy else ["!disabled"])

    def _changed(self) -> None:
        if not self._loading:
            self.dirty = True
            self.unsaved.configure(text="●  Unsaved changes")

    def _toggle_fields(self) -> None:
        if self.fields_open.get():
            self.fields_box.pack(fill="x", pady=(2, 4), after=self.fields_btn)
        else:
            self.fields_box.pack_forget()

    def _save(self) -> None:
        if "disabled" not in self.save_btn.state():
            self.on_save(self.draft())

    def apply_theme(self) -> None:
        self.text.apply_theme()


def _tooltip(widget: tk.Widget, text: str) -> None:
    """A small hover label for toolbar buttons."""
    tip: dict = {}

    def show(_e) -> None:
        if tip:
            return
        win = tk.Toplevel(widget)
        win.wm_overrideredirect(True)
        win.geometry(f"+{widget.winfo_rootx()}+{widget.winfo_rooty() + widget.winfo_height() + 2}")
        ttk.Label(win, text=text, padding=(6, 2), relief="solid", borderwidth=1).pack()
        tip["win"] = win

    def hide(_e) -> None:
        win = tip.pop("win", None)
        if win:
            win.destroy()
    widget.bind("<Enter>", show, add="+")
    widget.bind("<Leave>", hide, add="+")
