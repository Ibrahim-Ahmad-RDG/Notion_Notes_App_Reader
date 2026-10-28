"""Right-click Cut / Copy / Paste / Delete / Select All for every text field (Tkinter edition).

Installed once per application with ``install(root)``: it binds the widget
classes, so every entry, combobox, spinbox and text widget - including ones
created later in dialogs - gets the menu and Ctrl+A. Read-only text (the
preview, hover popups, the guide) offers Copy and Select All only; password
fields allow Paste but never Copy or Cut.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from notion_feed_reader.tk_ui import theming

ENTRY_CLASSES = ("TEntry", "Entry", "TCombobox", "TSpinbox", "Spinbox")
TEXT_CLASSES = ("Text",)


# ------------------------------------------------------------------ queries
def _is_text(w: tk.Misc) -> bool:
    return w.winfo_class() in TEXT_CLASSES


def _editable(w: tk.Misc) -> bool:
    try:
        if isinstance(w, ttk.Widget):
            return not w.instate(["disabled"]) and not w.instate(["readonly"])
        return str(w.cget("state")) == "normal"
    except tk.TclError:
        return False


def _is_secret(w: tk.Misc) -> bool:
    try:
        return not _is_text(w) and bool(str(w.cget("show")))
    except tk.TclError:
        return False


def _has_placeholder(w: tk.Misc) -> bool:
    """Grey hint text (see app._placeholder) is not real content."""
    try:
        return str(w.cget("style")) == "Hint.TEntry"
    except tk.TclError:
        return False


def _selection(w: tk.Misc) -> str:
    try:
        if _is_text(w):
            return w.get("sel.first", "sel.last")
        if w.selection_present():
            return w.selection_get()
    except tk.TclError:
        pass
    return ""


def _content(w: tk.Misc) -> str:
    if _has_placeholder(w):
        return ""
    return w.get("1.0", "end-1c") if _is_text(w) else w.get()


def _clipboard(w: tk.Misc) -> str:
    try:
        return w.clipboard_get()
    except tk.TclError:
        return ""


# ------------------------------------------------------------------ actions
def select_all(w: tk.Misc) -> str:
    if _has_placeholder(w):
        return "break"
    if _is_text(w):
        w.tag_add("sel", "1.0", "end-1c")
        w.mark_set("insert", "end-1c")
    else:
        w.selection_range(0, "end")
        w.icursor("end")
    w.focus_set()
    return "break"


def copy(w: tk.Misc) -> None:
    text = _selection(w)
    if text and not _is_secret(w):
        w.clipboard_clear()
        w.clipboard_append(text)


def delete_selection(w: tk.Misc) -> None:
    try:
        if _is_text(w):
            w.delete("sel.first", "sel.last")
        elif w.selection_present():
            w.delete("sel.first", "sel.last")
    except tk.TclError:
        pass


def cut(w: tk.Misc) -> None:
    if _is_secret(w):
        return
    copy(w)
    delete_selection(w)


def paste(w: tk.Misc) -> None:
    text = _clipboard(w)
    if not text:
        return
    w.focus_set()  # clears a grey hint first (it is removed on focus-in)
    w.update_idletasks()
    delete_selection(w)
    w.insert("insert", text if _is_text(w) else " ".join(text.split("\n")).strip())


def actions(w: tk.Misc) -> list[tuple[str, bool, Callable[[], None]]]:
    """Menu entries for ``w`` as (label, enabled, command); None label = separator."""
    editable = _editable(w)
    has_sel = bool(_selection(w))
    secret = _is_secret(w)
    entries: list[tuple[str, bool, Callable[[], None]]] = []
    if editable:
        entries.append(("Cut", has_sel and not secret, lambda: cut(w)))
    entries.append(("Copy", has_sel and not secret, lambda: copy(w)))
    if editable:
        entries.append(("Paste", bool(_clipboard(w)), lambda: paste(w)))
        entries.append(("Delete", has_sel, lambda: delete_selection(w)))
    entries.append(("", False, lambda: None))  # separator
    entries.append(("Select All", bool(_content(w)), lambda: select_all(w)))
    return entries


def show_menu(event: tk.Event) -> str:
    w = event.widget
    if not isinstance(w, tk.Misc):
        return "break"
    menu = tk.Menu(w, tearoff=False)
    for label, enabled, command in actions(w):
        if not label:
            menu.add_separator()
        else:
            menu.add_command(label=label, command=command, state="normal" if enabled else "disabled",
                             accelerator={"Cut": "Ctrl+X", "Copy": "Ctrl+C", "Paste": "Ctrl+V",
                                          "Select All": "Ctrl+A", "Delete": "Del"}.get(label, ""))
    try:
        theming.style_menu(menu).tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()
    return "break"


def install(root: tk.Misc) -> None:
    for cls in ENTRY_CLASSES + TEXT_CLASSES:
        root.bind_class(cls, "<Button-3>", show_menu, add="+")
        root.bind_class(cls, "<Control-a>", lambda e: select_all(e.widget))
        root.bind_class(cls, "<Control-A>", lambda e: select_all(e.widget))
