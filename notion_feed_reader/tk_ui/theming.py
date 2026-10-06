"""Apply themes to the Tkinter edition.

Light keeps the native Windows look ("vista"); the other themes use "clam",
the ttk theme that honours custom colours. Labels use named styles
(Muted.TLabel, Link.TLabel, Error.TLabel) instead of fixed colours, so they
follow the theme too.
"""
from __future__ import annotations

import sys
import tkinter as tk
from tkinter import ttk

from notion_feed_reader import themes
from notion_feed_reader.themes import Theme

_current: Theme = themes.LIGHT


def current() -> Theme:
    return _current


def apply(root: tk.Misc, t: Theme) -> None:
    global _current
    _current = t
    style = ttk.Style(root)
    native = t.key == "light" and sys.platform == "win32" and "vista" in style.theme_names()
    style.theme_use("vista" if native else "clam")

    style.configure(".", background=t.window, foreground=t.text, fieldbackground=t.input,
                    bordercolor=t.border, lightcolor=t.button, darkcolor=t.button, troughcolor=t.window,
                    selectbackground=t.accent, selectforeground=t.accent_text, insertcolor=t.text,
                    arrowcolor=t.text, focuscolor=t.accent)
    style.map(".", foreground=[("disabled", t.muted)])
    style.configure("TFrame", background=t.window)
    style.configure("TLabel", background=t.window, foreground=t.text)
    style.configure("Muted.TLabel", foreground=t.muted)
    style.configure("Link.TLabel", foreground=t.link)
    style.configure("Error.TLabel", foreground="#ff8a80" if t.dark else "#b00020")
    style.configure("TButton", background=t.button, foreground=t.text, bordercolor=t.border)
    style.map("TButton", background=[("disabled", t.window), ("pressed", t.border), ("active", t.alt_row)],
              foreground=[("disabled", t.muted)])
    style.configure("TMenubutton", background=t.button, foreground=t.text)
    style.map("TMenubutton", background=[("active", t.alt_row)])
    # Menu bar: flat buttons without the drop-down arrow, on the window colour.
    style.configure("Menubar.TFrame", background=t.window)
    style.layout("Menubar.TMenubutton", [("Menubutton.padding", {"sticky": "nswe", "children": [
        ("Menubutton.label", {"sticky": "nswe"})]})])
    style.configure("Menubar.TMenubutton", background=t.window, foreground=t.text, padding=(8, 3),
                    relief="flat", borderwidth=0)
    style.map("Menubar.TMenubutton", background=[("pressed", t.accent), ("active", t.alt_row)],
              foreground=[("pressed", t.accent_text), ("active", t.text)])
    themes.set_native_menus_dark(t.dark)  # drop-down menus are native Windows menus
    style.configure("TEntry", fieldbackground=t.input, foreground=t.text, insertcolor=t.text)
    style.configure("Hint.TEntry", fieldbackground=t.input, foreground=t.muted, insertcolor=t.text)
    style.configure("TCombobox", fieldbackground=t.input, foreground=t.text, background=t.button,
                    arrowcolor=t.text)
    style.map("TCombobox", fieldbackground=[("readonly", t.input)], foreground=[("readonly", t.text)],
              selectbackground=[("readonly", t.input)], selectforeground=[("readonly", t.text)])
    for name in ("TCheckbutton", "TRadiobutton"):
        style.configure(name, background=t.window, foreground=t.text, indicatorbackground=t.input,
                        indicatorforeground=t.text)
        style.map(name, background=[("active", t.window)], indicatorbackground=[("selected", t.input)])
    style.configure("Treeview", background=t.surface, fieldbackground=t.surface, foreground=t.text,
                    bordercolor=t.border)
    style.map("Treeview", background=[("selected", t.accent)], foreground=[("selected", t.accent_text)])
    style.configure("Treeview.Heading", background=t.button, foreground=t.text, bordercolor=t.border)
    style.map("Treeview.Heading", background=[("active", t.alt_row)])
    style.configure("TNotebook", background=t.window, bordercolor=t.border)
    style.configure("TNotebook.Tab", background=t.button, foreground=t.text, bordercolor=t.border)
    style.map("TNotebook.Tab", background=[("selected", t.surface)])
    style.configure("TLabelframe", background=t.window, bordercolor=t.border)
    style.configure("TLabelframe.Label", background=t.window, foreground=t.text)
    style.configure("TPanedwindow", background=t.window)
    style.configure("TSeparator", background=t.border)
    for name in ("TScrollbar", "Vertical.TScrollbar", "Horizontal.TScrollbar"):
        style.configure(name, background=t.button, troughcolor=t.window, bordercolor=t.border, arrowcolor=t.text)
    style.configure("Horizontal.TProgressbar", background=t.accent, troughcolor=t.window, bordercolor=t.border)

    # Classic Tk widgets and combobox drop-down lists.
    root.configure(background=t.window)
    for pattern, value in (("*Toplevel.background", t.window),
                           ("*TCombobox*Listbox.background", t.input),
                           ("*TCombobox*Listbox.foreground", t.text),
                           ("*TCombobox*Listbox.selectBackground", t.accent),
                           ("*TCombobox*Listbox.selectForeground", t.accent_text)):
        root.option_add(pattern, value)
    _restyle_existing(root, t)
    title_bars(root, t)


def _restyle_existing(widget: tk.Misc, t: Theme) -> None:
    """Colour classic widgets that already exist (option_add only affects new ones)."""
    for child in widget.winfo_children():
        if isinstance(child, tk.Toplevel):
            child.configure(background=t.window)
        if isinstance(child, ttk.Combobox):
            try:
                popdown = child.tk.call("ttk::combobox::PopdownWindow", child)
                child.tk.call(f"{popdown}.f.l", "configure", "-background", t.input, "-foreground", t.text,
                              "-selectbackground", t.accent, "-selectforeground", t.accent_text)
            except tk.TclError:
                pass
        _restyle_existing(child, t)


def title_bars(root: tk.Misc, t: Theme) -> None:
    """Title bar in the theme's colours for the main window and every dialog."""
    for window in [root] + [w for w in _all_toplevels(root)]:
        set_title_bar(window, t)


def set_title_bar(window: tk.Misc, t: Theme | None = None) -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        themes.style_title_bar(hwnd, t or _current)
    except (tk.TclError, Exception):
        pass


def _all_toplevels(widget: tk.Misc):
    for child in widget.winfo_children():
        if isinstance(child, tk.Toplevel):
            yield child
        yield from _all_toplevels(child)
