"""Field filters for the release-notes table (Tkinter edition)."""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from notion_feed_reader import feed_view
from notion_feed_reader.feed_view import NO_VALUE_OPERATORS, OPERATORS, FieldFilter
from notion_feed_reader.models import Feed

_DATE_OK = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class FilterRow(ttk.Frame):
    def __init__(self, master, feed: Feed, flt: FieldFilter, on_change: Callable[[], None],
                 on_remove: Callable[["FilterRow"], None]) -> None:
        super().__init__(master)
        self.feed = feed
        self.on_change = on_change
        self.field_var = tk.StringVar(value=flt.field)
        self.op_var = tk.StringVar(value=flt.op)
        self.value_var = tk.StringVar(value=flt.value)

        ttk.Label(self, text="Where").pack(side="left", padx=(0, 4))
        self.field = ttk.Combobox(self, textvariable=self.field_var, state="readonly", width=20,
                                  values=feed_view.columns(feed))
        self.field.pack(side="left")
        self.op = ttk.Combobox(self, textvariable=self.op_var, state="readonly", width=16)
        self.op.pack(side="left", padx=4)
        self.value_frame = ttk.Frame(self)
        self.value_frame.pack(side="left", fill="x", expand=True)
        self.value = ttk.Combobox(self.value_frame, textvariable=self.value_var, width=30)
        self.hint = ttk.Label(self.value_frame, text="", style="Muted.TLabel")
        ttk.Button(self, text="✕", width=3, command=lambda: on_remove(self)).pack(side="left", padx=(4, 0))

        self._configure(keep_op=True)
        self.field.bind("<<ComboboxSelected>>", lambda _e: self._configure(keep_op=False, clear=True))
        self.op.bind("<<ComboboxSelected>>", lambda _e: self._configure(keep_op=True))
        self.value.bind("<<ComboboxSelected>>", lambda _e: self.on_change())
        self.value_var.trace_add("write", lambda *_: self._on_value())

    def _kind(self) -> str:
        return feed_view.field_kind(self.feed, self.field_var.get())

    def _configure(self, keep_op: bool, clear: bool = False) -> None:
        kind = self._kind()
        ops = OPERATORS[kind]
        self.op.configure(values=ops)
        if not keep_op or self.op_var.get() not in ops:
            self.op_var.set(ops[0])
        if clear:
            self.value_var.set("")
        values = feed_view.distinct_values(self.feed, self.field_var.get())
        self.value.configure(values=values, state="readonly" if kind == "checkbox" else "normal")
        if kind == "checkbox" and self.value_var.get() not in values:
            self.value_var.set("Yes")
        self.hint.configure(text="YYYY-MM-DD" if kind == "date" else "")
        if self.op_var.get() in NO_VALUE_OPERATORS:
            self.value.pack_forget()
            self.hint.pack_forget()
        elif not self.value.winfo_manager():
            self.value.pack(side="left", fill="x", expand=True)
            self.hint.pack(side="left", padx=(4, 0))
        self.on_change()

    def _on_value(self) -> None:
        if self._kind() == "date":
            text = self.value_var.get().strip()
            valid = not text or bool(_DATE_OK.match(text))
            self.hint.configure(text="YYYY-MM-DD" if valid else "use YYYY-MM-DD",
                                style="Muted.TLabel" if valid else "Error.TLabel")
            if not valid:
                return
        self.on_change()

    def filter(self) -> FieldFilter:
        value = self.value_var.get()
        if self._kind() == "date" and value.strip() and not _DATE_OK.match(value.strip()):
            value = ""  # incomplete date: ignore until valid
        return FieldFilter(self.field_var.get(), self.op_var.get(), value)


class FilterPanel(ttk.Frame):
    """A list of 'Where <field> <operator> <value>' rows; all must match."""

    def __init__(self, master, on_change: Callable[[], None]) -> None:
        super().__init__(master)
        self.on_change = on_change
        self.feed: Optional[Feed] = None
        self.rows: list[FilterRow] = []
        self.rows_frame = ttk.Frame(self)
        self.rows_frame.pack(fill="x")
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=(4, 0))
        self.add_btn = ttk.Button(buttons, text="+ Add filter", command=self.add_filter)
        self.add_btn.pack(side="left")
        ttk.Button(buttons, text="Clear all", command=self.clear).pack(side="left", padx=4)
        ttk.Label(buttons, text="Release notes must match every filter.", style="Muted.TLabel").pack(side="left", padx=6)

    def set_feed(self, feed: Optional[Feed], filters: list[FieldFilter]) -> None:
        for row in self.rows:
            row.destroy()
        self.rows = []
        self.feed = feed
        self.add_btn.state(["!disabled"] if feed else ["disabled"])
        for f in filters:
            self._add(f)
        self.on_change()

    def add_filter(self) -> None:
        if not self.feed:
            return
        names = self.feed.property_names or ["Title"]
        self._add(FieldFilter(names[0], OPERATORS[feed_view.field_kind(self.feed, names[0])][0]))
        self.on_change()

    def _add(self, flt: FieldFilter) -> None:
        row = FilterRow(self.rows_frame, self.feed, flt, self._row_changed, self._remove)
        row.pack(fill="x", pady=2)
        self.rows.append(row)

    def _row_changed(self) -> None:
        if all(r.winfo_exists() for r in self.rows):
            self.on_change()

    def _remove(self, row: FilterRow) -> None:
        self.rows.remove(row)
        row.destroy()
        self.on_change()

    def clear(self) -> None:
        for row in self.rows:
            row.destroy()
        self.rows = []
        self.on_change()

    def filters(self) -> list[FieldFilter]:
        return [r.filter() for r in self.rows]

    def active_count(self) -> int:
        return sum(1 for f in self.filters() if not f.needs_value or f.value.strip())
