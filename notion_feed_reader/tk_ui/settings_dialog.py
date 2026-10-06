"""Settings dialog (Tkinter edition)."""
from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Optional

from notion_feed_reader import themes
from notion_feed_reader.export import ExportOptions
from notion_feed_reader.preferences import LIMITS, Preferences
from notion_feed_reader.tk_ui.dialogs import _Modal

FORMATS = [("Markdown (.md)", "markdown"), ("HTML (.html)", "html")]
LAYOUTS = [("One combined document", False), ("One file per release note + index", True)]
SCOPES = [("Ticked release notes", True), ("All release notes shown", False)]
THEME_LABELS = dict(themes.CHOICES)


class SettingsDialog(_Modal):
    """Edits Preferences; ``on_apply(prefs)`` runs on Apply and OK."""

    def __init__(self, master: tk.Misc, prefs: Preferences, on_apply: Callable[[Preferences], None], *,
                 clear_recent: Optional[Callable[[], None]] = None,
                 clear_filters: Optional[Callable[[], None]] = None,
                 open_data_folder: Optional[Callable[[], None]] = None) -> None:
        super().__init__(master, "Settings")
        self._base = prefs
        self.on_apply = on_apply
        self.v = {
            "reopen": tk.BooleanVar(), "recent_limit": tk.IntVar(), "theme": tk.StringVar(),
            "font_size": tk.IntVar(), "markdown": tk.BooleanVar(), "hover": tk.BooleanVar(),
            "hover_delay": tk.IntVar(), "fmt": tk.StringVar(), "layout": tk.StringVar(), "scope": tk.StringVar(),
            "props": tk.BooleanVar(), "body": tk.BooleanVar(), "export_md": tk.BooleanVar(),
            "export_dir": tk.StringVar(),
        }
        notebook = ttk.Notebook(self.body)
        notebook.pack(fill="both", expand=True)
        notebook.add(self._general(notebook, clear_recent, clear_filters, open_data_folder), text="General")
        notebook.add(self._appearance(notebook), text="Appearance")
        notebook.add(self._export(notebook), text="Export")

        buttons = ttk.Frame(self.body)
        buttons.pack(fill="x", pady=(12, 0))
        ttk.Button(buttons, text="Restore defaults", command=lambda: self.set_values(Preferences())).pack(side="left")
        ttk.Button(buttons, text="Apply", command=self._apply).pack(side="right")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(buttons, text="OK", command=self._ok, default="active").pack(side="right")
        self.bind("<Escape>", lambda _e: self.destroy())
        self.set_values(prefs)
        self._place()

    # --------------------------------------------------------------- tabs
    def _general(self, parent, clear_recent, clear_filters, open_data_folder) -> ttk.Frame:
        f = ttk.Frame(parent, padding=12)
        ttk.Checkbutton(f, text="Reopen the last release notes when the app starts",
                        variable=self.v["reopen"]).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(f, text="Recent list keeps").grid(row=1, column=0, sticky="w", pady=(10, 0))
        row = ttk.Frame(f)
        row.grid(row=1, column=1, sticky="w", pady=(10, 0))
        ttk.Spinbox(row, from_=LIMITS["recent_limit"][0], to=LIMITS["recent_limit"][1], width=5,
                    textvariable=self.v["recent_limit"]).pack(side="left")
        ttk.Label(row, text="items (pinned items are always kept)", style="Muted.TLabel").pack(side="left", padx=6)

        data = ttk.LabelFrame(f, text="Saved data", padding=(10, 6))
        data.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(14, 0))
        for label, callback, question in (
            ("Clear recent list (keeps pinned items)", clear_recent, "Clear the unpinned items from the Recent list?"),
            ("Clear saved filters", clear_filters, "Remove the filters saved for every database?"),
        ):
            if callback:
                ttk.Button(data, text=label, command=lambda cb=callback, q=question: self._confirm(q, cb)).pack(
                    anchor="w", pady=2)
        if open_data_folder:
            ttk.Button(data, text="Open app data folder (settings, error log)", command=open_data_folder).pack(
                anchor="w", pady=2)
        f.columnconfigure(1, weight=1)
        return f

    def _appearance(self, parent) -> ttk.Frame:
        f = ttk.Frame(parent, padding=12)
        ttk.Label(f, text="Theme").grid(row=0, column=0, sticky="w")
        ttk.Combobox(f, textvariable=self.v["theme"], state="readonly", width=28,
                     values=[label for _, label in themes.CHOICES]).grid(row=0, column=1, sticky="w")
        ttk.Label(f, text="Preview text size").grid(row=1, column=0, sticky="w", pady=(8, 0))
        size = ttk.Frame(f)
        size.grid(row=1, column=1, sticky="w", pady=(8, 0))
        ttk.Spinbox(size, from_=LIMITS["preview_font_size"][0], to=LIMITS["preview_font_size"][1], width=5,
                    textvariable=self.v["font_size"]).pack(side="left")
        ttk.Label(size, text="pt", style="Muted.TLabel").pack(side="left", padx=4)
        ttk.Checkbutton(f, text="Format Markdown typed into Notion (## headings, - lists, **bold**…)",
                        variable=self.v["markdown"]).grid(row=2, column=0, columnspan=2, sticky="w", pady=(10, 0))
        ttk.Checkbutton(f, text="Preview release notes and pages on hover", variable=self.v["hover"],
                        command=self._sync_hover).grid(row=3, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Label(f, text="Hover delay").grid(row=4, column=0, sticky="w", pady=(8, 0))
        delay = ttk.Frame(f)
        delay.grid(row=4, column=1, sticky="w", pady=(8, 0))
        self.delay_box = ttk.Spinbox(delay, from_=LIMITS["hover_delay_ms"][0], to=LIMITS["hover_delay_ms"][1],
                                     increment=100, width=6, textvariable=self.v["hover_delay"])
        self.delay_box.pack(side="left")
        ttk.Label(delay, text="ms", style="Muted.TLabel").pack(side="left", padx=4)
        return f

    def _export(self, parent) -> ttk.Frame:
        f = ttk.Frame(parent, padding=12)
        ttk.Label(f, text="Defaults for the Export dialog:", style="Muted.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w")
        for r, (label, var, options) in enumerate((("Format", "fmt", FORMATS), ("Layout", "layout", LAYOUTS),
                                                   ("Export", "scope", SCOPES)), start=1):
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=(6, 0))
            ttk.Combobox(f, textvariable=self.v[var], state="readonly", width=34,
                         values=[o[0] for o in options]).grid(row=r, column=1, columnspan=2, sticky="w", pady=(6, 0))
        for r, (text, var) in enumerate((("Include database properties", "props"),
                                         ("Include page content", "body"),
                                         ("Format Markdown typed into Notion", "export_md")), start=4):
            ttk.Checkbutton(f, text=text, variable=self.v[var]).grid(row=r, column=0, columnspan=3, sticky="w",
                                                                     pady=(4, 0))
        ttk.Label(f, text="Default folder").grid(row=7, column=0, sticky="w", pady=(10, 0))
        ttk.Entry(f, textvariable=self.v["export_dir"], width=34).grid(row=7, column=1, sticky="ew", pady=(10, 0))
        ttk.Button(f, text="Browse…", command=self._browse).grid(row=7, column=2, padx=(4, 0), pady=(10, 0))
        ttk.Label(f, text="Leave empty to use Documents.", style="Muted.TLabel").grid(row=8, column=1, sticky="w")
        f.columnconfigure(1, weight=1)
        return f

    # ------------------------------------------------------------- values
    def set_values(self, p: Preferences) -> None:
        v, e = self.v, p.export_options
        v["reopen"].set(p.reopen_last)
        v["recent_limit"].set(p.recent_limit)
        v["theme"].set(THEME_LABELS.get(p.theme, THEME_LABELS[themes.SYSTEM]))
        v["font_size"].set(p.preview_font_size)
        v["markdown"].set(p.interpret_markdown)
        v["hover"].set(p.hover_preview)
        v["hover_delay"].set(p.hover_delay_ms)
        v["fmt"].set(_label(FORMATS, e.fmt))
        v["layout"].set(_label(LAYOUTS, e.per_entry))
        v["scope"].set(_label(SCOPES, e.checked_only))
        v["props"].set(e.include_properties)
        v["body"].set(e.include_body)
        v["export_md"].set(e.interpret_markdown)
        v["export_dir"].set(p.export_dir)
        self._sync_hover()

    def values(self) -> Preferences:
        v = self.v
        theme = next((k for k, label in themes.CHOICES if label == v["theme"].get()), themes.SYSTEM)
        export = ExportOptions(fmt=_value(FORMATS, v["fmt"].get()), per_entry=_value(LAYOUTS, v["layout"].get()),
                               checked_only=_value(SCOPES, v["scope"].get()), include_properties=v["props"].get(),
                               include_body=v["body"].get(), interpret_markdown=v["export_md"].get())
        return replace(self._base, reopen_last=v["reopen"].get(), recent_limit=_int(v["recent_limit"], 15),
                       theme=theme, preview_font_size=_int(v["font_size"], 10),
                       interpret_markdown=v["markdown"].get(), hover_preview=v["hover"].get(),
                       hover_delay_ms=_int(v["hover_delay"], 600), export_options=export,
                       export_dir=v["export_dir"].get().strip()).normalized()

    # ------------------------------------------------------------ actions
    def _sync_hover(self) -> None:
        self.delay_box.state(["!disabled"] if self.v["hover"].get() else ["disabled"])

    def _browse(self) -> None:
        folder = filedialog.askdirectory(parent=self, initialdir=self.v["export_dir"].get() or None,
                                         title="Default export folder")
        if folder:
            self.v["export_dir"].set(folder)

    def _confirm(self, question: str, callback: Callable[[], None]) -> None:
        if messagebox.askyesno("Settings", question, parent=self):
            callback()

    def _apply(self) -> None:
        self._base = self.values()
        self.set_values(self._base)  # show corrected values (e.g. numbers clamped to their range)
        self.on_apply(self._base)

    def _ok(self) -> None:
        self._apply()
        self.destroy()


def _label(options, value) -> str:
    return next((label for label, v in options if v == value), options[0][0])


def _value(options, label):
    return next((v for lab, v in options if lab == label), options[0][1])


def _int(var: tk.Variable, default: int) -> int:
    try:
        return int(var.get())
    except (tk.TclError, ValueError):
        return default
