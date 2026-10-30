"""Managing notes (Tkinter edition): the Manage notes window and the dialog that sets a field on several notes."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from notion_feed_reader import feed_view
from notion_feed_reader.models import Entry, Feed
from notion_feed_reader.notes import NoteError, bulk_value, choices_for, editable_fields, field_kind, notes_word
from notion_feed_reader.tk_ui.dialogs import _Modal

TICK_ON, TICK_OFF = "☑", "☐"
MAX_FIELD_COLUMNS = 4


class SetFieldDialog(_Modal):
    """Pick a field and the value to give it on every chosen note; ``show()`` returns (field, value) or None."""

    def __init__(self, master: tk.Misc, feed: Feed, count: int) -> None:
        super().__init__(master, "Set a field")
        self.feed = feed
        self.result: Optional[tuple[str, str]] = None
        self.field_var = tk.StringVar(value=(editable_fields(feed) or [""])[0])
        self.value_var = tk.StringVar()
        grid = ttk.Frame(self.body)
        grid.pack(fill="x")
        ttk.Label(grid, text="Field").grid(row=0, column=0, sticky="w", padx=(0, 10), pady=4)
        ttk.Combobox(grid, textvariable=self.field_var, values=editable_fields(feed), state="readonly",
                     width=32).grid(row=0, column=1, sticky="we", pady=4)
        ttk.Label(grid, text="New value").grid(row=1, column=0, sticky="w", padx=(0, 10), pady=4)
        self.value_box = ttk.Frame(grid)
        self.value_box.grid(row=1, column=1, sticky="we", pady=4)
        self.hint = ttk.Label(grid, style="Muted.TLabel")
        self.hint.grid(row=2, column=1, sticky="w")
        grid.columnconfigure(1, weight=1)
        ttk.Label(self.body, style="Muted.TLabel", wraplength=380, justify="left",
                  text=f"The same value is saved to {notes_word(count)} in Notion. Leave it empty to clear "
                       "the field.").pack(anchor="w", pady=(8, 0))
        self.error = ttk.Label(self.body, style="Error.TLabel", wraplength=380, justify="left")
        buttons = ttk.Frame(self.body)
        buttons.pack(side="bottom", fill="x", pady=(14, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(buttons, text=f"Set on {notes_word(count)}", style="Accent.TButton", command=self._ok,
                   default="active").pack(side="right", padx=(0, 6))
        self.field_var.trace_add("write", lambda *_: self._field_changed())
        self._field_changed()
        self.bind("<Return>", lambda _e: self._ok())
        self.bind("<Escape>", lambda _e: self.destroy())
        self._place()

    def _field_changed(self) -> None:
        for child in self.value_box.winfo_children():
            child.destroy()
        name = self.field_var.get()
        kind = field_kind(self.feed, name)
        self.value_var.set("Yes" if kind == "checkbox" else "")
        if kind in ("choice", "checkbox"):
            values = ["Yes", "No"] if kind == "checkbox" else [""] + choices_for(self.feed, name)
            ttk.Combobox(self.value_box, textvariable=self.value_var, values=values, state="readonly",
                         width=32).pack(fill="x")
        else:
            ttk.Entry(self.value_box, textvariable=self.value_var, width=34).pack(fill="x")
        hint = {"date": "YYYY-MM-DD", "choices": "Comma-separated, e.g. UI, API", "number": "A number"}.get(kind, "")
        self.hint.configure(text=hint)
        if hint:
            self.hint.grid()
        else:
            self.hint.grid_remove()
        self.error.pack_forget()

    def _ok(self) -> None:
        name, value = self.field_var.get(), self.value_var.get()
        try:
            bulk_value(self.feed, name, value)
        except NoteError as exc:
            self.error.configure(text=str(exc))
            self.error.pack(anchor="w", pady=(8, 0))
            return
        self.result = (name, value)
        self.destroy()

    def show(self) -> Optional[tuple[str, str]]:
        self.wait_window(self)
        return self.result


class ManageNotesWindow(tk.Toplevel):
    """Every note of the open database in one list: search, sort, tick, then delete, duplicate or set a field.

    The actions are the main window's (``delete``, ``duplicate``, ``set_field``), so they ask, save and
    reload in one place; the list follows the main window's feed through ``set_feed``."""

    def __init__(self, master: tk.Misc, feed: Feed, *, delete: Callable[[list[Entry]], None],
                 duplicate: Callable[[Entry], None], set_field: Callable[[list[Entry]], None],
                 reason: Callable[[], str] = lambda: "") -> None:
        super().__init__(master)
        self.title("Manage notes")
        self.geometry("860x540")
        self.minsize(560, 320)
        self.transient(master.winfo_toplevel())
        self._delete, self._duplicate, self._set_field, self._reason = delete, duplicate, set_field, reason
        self.feed: Optional[Feed] = None
        self.ticked: set[str] = set()
        self.entries: dict[str, Entry] = {}
        self.sort_key, self.sort_desc = "title", False
        self.search_var = tk.StringVar()

        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        top = ttk.Frame(body)
        top.pack(fill="x")
        self.heading = ttk.Label(top, style="SettingsHeading.TLabel")
        self.heading.pack(side="left")
        search = ttk.Entry(top, textvariable=self.search_var, width=30)
        search.pack(side="right")
        ttk.Label(top, text="Search").pack(side="right", padx=(0, 6))
        self.search_var.trace_add("write", lambda *_: self._fill())

        ticks = ttk.Frame(body)
        ticks.pack(fill="x", pady=(8, 4))
        ttk.Button(ticks, text="Tick all shown", command=lambda: self._tick_shown(True)).pack(side="left")
        ttk.Button(ticks, text="Untick all", command=lambda: self._tick_shown(False, every=True)).pack(
            side="left", padx=4)
        self.count = ttk.Label(ticks, style="Muted.TLabel")
        self.count.pack(side="right")

        actions = ttk.Frame(body)  # packed before the list, so a small window shrinks the list, not these
        actions.pack(side="bottom", fill="x", pady=(8, 0))
        self.access = ttk.Label(body, style="Muted.TLabel", wraplength=820, justify="left")
        self.access.pack(side="bottom", anchor="w", pady=(6, 0))
        frame = ttk.Frame(body)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, show="headings", selectmode="extended")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Button-1>", self._on_click)
        self.tree.bind("<space>", lambda _e: self._toggle(*self.tree.selection()) or "break")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._update())

        self.duplicate_btn = ttk.Button(actions, text="Duplicate", command=self._do_duplicate)
        self.duplicate_btn.pack(side="left")
        self.set_btn = ttk.Button(actions, text="Set a field…", command=lambda: self._set_field(self.chosen()))
        self.set_btn.pack(side="left", padx=4)
        self.delete_btn = ttk.Button(actions, text="Delete…", command=lambda: self._delete(self.chosen()))
        self.delete_btn.pack(side="left")
        ttk.Button(actions, text="Close", command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda _e: self.destroy())
        self.set_feed(feed)
        search.focus_set()

    # ---------------------------------------------------------------- contents
    def set_feed(self, feed: Feed) -> None:
        """Show ``feed``'s notes, keeping the ticks of notes that are still there."""
        same = self.feed is not None and self.feed.id == feed.id
        self.feed = feed
        self.entries = {e.id: e for e in feed.entries}
        self.ticked = {i for i in self.ticked if i in self.entries} if same else set()
        self.heading.configure(text=feed.title)
        self.columns = [n for n in feed.property_names if n in editable_fields(feed)][:MAX_FIELD_COLUMNS]
        keys = ["tick", "title"] + [f"f{i}" for i in range(len(self.columns))]
        self.tree.configure(columns=keys)
        self.tree.heading("tick", text=TICK_ON, command=lambda: self._tick_shown(True))
        self.tree.column("tick", width=34, stretch=False, anchor="center")
        for key, label in zip(keys[1:], ["Title"] + self.columns):
            self.tree.heading(key, text=label, command=lambda k=key: self._sort(k))
            self.tree.column(key, width=300 if key == "title" else 130, stretch=key == "title")
        self._fill()

    def _values(self, entry: Entry) -> list[str]:
        return [entry.title] + [feed_view.field_display(self.feed, entry, n) for n in self.columns]

    def _fill(self) -> None:
        text = self.search_var.get()
        shown = [e for e in self.entries.values() if not text or feed_view.matches(self.feed, e, text)]
        col = 0 if self.sort_key == "title" else int(self.sort_key[1:]) + 1
        shown.sort(key=lambda e: self._values(e)[col].lower(), reverse=self.sort_desc)
        selected = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        for e in shown:
            self.tree.insert("", "end", iid=e.id, values=[TICK_ON if e.id in self.ticked else TICK_OFF]
                             + self._values(e))
        keep = [i for i in selected if self.tree.exists(i)]
        if keep:
            self.tree.selection_set(keep)
        self._update()

    def _sort(self, key: str) -> None:
        self.sort_desc = not self.sort_desc if self.sort_key == key else False
        self.sort_key = key
        self._fill()

    def _on_click(self, event) -> None:
        if self.tree.identify_region(event.x, event.y) == "cell" and self.tree.identify_column(event.x) == "#1":
            self._toggle(self.tree.identify_row(event.y))

    def _toggle(self, *iids: str) -> None:
        for iid in iids:
            if iid in self.entries:
                on = iid not in self.ticked
                (self.ticked.add if on else self.ticked.discard)(iid)
                self.tree.set(iid, "tick", TICK_ON if on else TICK_OFF)
        self._update()

    def _tick_shown(self, on: bool, every: bool = False) -> None:
        ids = list(self.entries) if every else list(self.tree.get_children())
        for iid in ids:
            (self.ticked.add if on else self.ticked.discard)(iid)
            if self.tree.exists(iid):
                self.tree.set(iid, "tick", TICK_ON if on else TICK_OFF)
        self._update()

    def chosen(self, ticked_only: bool = False) -> list[Entry]:
        """The ticked notes; with none ticked, the selected ones (so one click is enough for one note)."""
        if self.ticked or ticked_only:
            return [self.entries[i] for i in self.entries if i in self.ticked]
        return [self.entries[i] for i in self.tree.selection() if i in self.entries]

    def _do_duplicate(self) -> None:
        chosen = self.chosen()
        if len(chosen) == 1:
            self.destroy()
            self._duplicate(chosen[0])

    def _update(self) -> None:
        chosen = len(self.chosen())
        self.count.configure(text=f"{len(self.tree.get_children())} of {len(self.entries)} shown · "
                                  f"{len(self.ticked)} ticked")
        reason = self._reason()
        self.access.configure(text=f"🔒 {reason}" if reason else
                              "Tick notes (or select them) and choose an action. Deleted notes go to Notion's "
                              "Trash, where you can restore them.")
        can = not reason

        def state(button: ttk.Button, on: bool) -> None:
            button.state(["!disabled"] if on else ["disabled"])
        state(self.duplicate_btn, can and chosen == 1)
        state(self.set_btn, can and chosen > 0 and bool(editable_fields(self.feed)))
        state(self.delete_btn, can and chosen > 0)
        self.set_btn.configure(text=f"Set a field on {notes_word(chosen)}…" if chosen else "Set a field…")
        self.delete_btn.configure(text=f"Delete {notes_word(chosen)}…" if chosen else "Delete…")

    def refresh_access(self) -> None:
        self._update()
