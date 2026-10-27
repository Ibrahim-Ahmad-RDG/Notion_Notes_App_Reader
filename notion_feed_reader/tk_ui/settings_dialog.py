"""Settings dialog (Tkinter edition)."""
from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Optional

from notion_feed_reader import changelog, themes
from notion_feed_reader.export import ExportOptions
from notion_feed_reader.preferences import LIMITS, LOGIN_METHODS, Preferences
from notion_feed_reader.tk_ui.dialogs import _Modal

FORMATS = [("Markdown (.md)", "markdown"), ("HTML (.html)", "html"), ("Word document (.docx)", "docx")]
LAYOUTS = [("One combined document", False), ("One file per note + index", True)]
SCOPES = [("Ticked notes", True), ("All notes shown", False)]
THEME_LABELS = dict(themes.CHOICES)
METHODS = [(label, key) for key, label in LOGIN_METHODS]  # (label, value) like the lists above


class SettingsDialog(_Modal):
    """Edits Preferences; ``on_apply(prefs)`` runs on Apply and OK."""

    def __init__(self, master: tk.Misc, prefs: Preferences, on_apply: Callable[[Preferences], None], *,
                 clear_recent: Optional[Callable[[], None]] = None,
                 clear_filters: Optional[Callable[[], None]] = None,
                 open_data_folder: Optional[Callable[[], None]] = None,
                 account_status: Optional[Callable[[], list[str]]] = None,
                 is_signed_in: Optional[Callable[[], bool]] = None,
                 sign_in: Optional[Callable[[], None]] = None,
                 sign_out: Optional[Callable[[], None]] = None,
                 view_change_logs: Optional[Callable[[], None]] = None,
                 offline_info: Optional[Callable[[], str]] = None,
                 clear_offline: Optional[Callable[[], None]] = None,
                 tab: str = "") -> None:
        super().__init__(master, "Settings")
        self._base = prefs
        self.on_apply = on_apply
        self._account_status = account_status or (lambda: ["Not signed in."])
        self._is_signed_in = is_signed_in or (lambda: False)
        self._sign_in, self._sign_out = sign_in, sign_out
        self.v = {
            "reopen": tk.BooleanVar(), "recent_limit": tk.IntVar(), "theme": tk.StringVar(),
            "font_size": tk.IntVar(), "markdown": tk.BooleanVar(), "hover": tk.BooleanVar(),
            "hover_delay": tk.IntVar(), "fmt": tk.StringVar(), "layout": tk.StringVar(), "scope": tk.StringVar(),
            "props": tk.BooleanVar(), "body": tk.BooleanVar(), "export_md": tk.BooleanVar(),
            "export_dir": tk.StringVar(),
            "remember_sign_in": tk.BooleanVar(), "auto_sign_in": tk.BooleanVar(), "login_method": tk.StringVar(),
            "clear_browser": tk.BooleanVar(),
            "cl_enabled": tk.BooleanVar(), "cl_feeds": tk.BooleanVar(), "cl_rows": tk.BooleanVar(),
            "cl_always": tk.BooleanVar(), "cl_dir": tk.StringVar(), "cl_contents": tk.BooleanVar(),
            "off_enabled": tk.BooleanVar(), "off_contents": tk.BooleanVar(),
        }
        self.notebook = notebook = ttk.Notebook(self.body)
        notebook.pack(fill="both", expand=True)
        notebook.add(self._general(notebook, clear_recent, clear_filters, open_data_folder), text="General")
        notebook.add(self._account(notebook), text="Account")
        notebook.add(self._appearance(notebook), text="Appearance")
        notebook.add(self._export(notebook), text="Export")
        notebook.add(self._changelog(notebook, view_change_logs), text="Change log")
        notebook.add(self._offline(notebook, offline_info, clear_offline), text="Offline")
        for i in range(notebook.index("end")):
            if notebook.tab(i, "text") == tab:
                notebook.select(i)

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
        ttk.Checkbutton(f, text="Reopen what I was viewing last time (otherwise the app starts on an empty page)",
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

    def _account(self, parent) -> ttk.Frame:
        f = ttk.Frame(parent, padding=12)
        account = ttk.LabelFrame(f, text="Account", padding=(10, 6))
        account.pack(fill="x")
        self.account_label = ttk.Label(account, justify="left", wraplength=460)
        self.account_label.pack(anchor="w")
        row = ttk.Frame(account)
        row.pack(anchor="w", pady=(8, 2))
        self.sign_in_btn = ttk.Button(row, text="Sign in…", command=self._do_sign_in)
        self.sign_in_btn.pack(side="left")
        self.sign_out_btn = ttk.Button(row, text="Sign out", command=self._do_sign_out)
        self.sign_out_btn.pack(side="left", padx=6)

        options = ttk.LabelFrame(f, text="Login options", padding=(10, 6))
        options.pack(fill="x", pady=(12, 0))
        ttk.Checkbutton(options, text="Keep me signed in on this computer (Windows Credential Manager)",
                        variable=self.v["remember_sign_in"], command=self._sync_remember).pack(anchor="w")
        self.auto_box = ttk.Checkbutton(options, text="Sign in automatically when the app starts",
                                        variable=self.v["auto_sign_in"])
        self.auto_box.pack(anchor="w", pady=(4, 0))
        method_row = ttk.Frame(options)
        method_row.pack(anchor="w", pady=(8, 0))
        ttk.Label(method_row, text="Sign-in window opens on").pack(side="left")
        ttk.Combobox(method_row, textvariable=self.v["login_method"], state="readonly", width=34,
                     values=[label for label, _ in METHODS]).pack(side="left", padx=6)
        ttk.Checkbutton(options, text="Signing out also clears the Notion login in the sign-in window",
                        variable=self.v["clear_browser"]).pack(anchor="w", pady=(8, 0))
        ttk.Label(options, style="Muted.TLabel", wraplength=460, justify="left",
                  text="Turning off “Keep me signed in” removes the saved sign-in when you press Apply; "
                       "you stay signed in until the app closes.").pack(anchor="w", pady=(8, 0))
        self.refresh_account()
        return f

    def refresh_account(self) -> None:
        self.account_label.configure(text="\n".join(self._account_status()))
        signed_in = self._is_signed_in()
        self.sign_in_btn.configure(text="Switch account…" if signed_in else "Sign in…")
        self.sign_in_btn.state(["!disabled"] if self._sign_in else ["disabled"])
        self.sign_out_btn.state(["!disabled"] if signed_in and self._sign_out else ["disabled"])

    def _do_sign_in(self) -> None:
        if self._sign_in:
            self._sign_in()
        if self.winfo_exists():
            self.grab_set()  # the sign-in window took the grab while it was open
            self.refresh_account()

    def _do_sign_out(self) -> None:
        if self._sign_out:
            self._sign_out()
        if self.winfo_exists():
            self.refresh_account()

    def _sync_remember(self) -> None:
        self.auto_box.state(["!disabled"] if self.v["remember_sign_in"].get() else ["disabled"])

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
        ttk.Checkbutton(f, text="Preview notes and pages on hover", variable=self.v["hover"],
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

    def _changelog(self, parent, view_change_logs) -> ttk.Frame:
        f = ttk.Frame(parent, padding=12)
        for r, (text, var) in enumerate((
                ("Write a change log when workspaces are refreshed (F5)", "cl_enabled"),
                ("Write a change log when a page or database is loaded or reloaded (Ctrl+R)", "cl_feeds"),
                ("Compare the notes inside databases, not only the list of pages", "cl_rows"),
                ("Compare each note's page content and log it in full when it changes", "cl_contents"),
                ("Write a log even when nothing changed", "cl_always"))):
            ttk.Checkbutton(f, text=text, variable=self.v[var]).grid(row=r, column=0, columnspan=4, sticky="w",
                                                                     pady=(0 if r == 0 else 4, 0))
        ttk.Label(f, text="Log folder").grid(row=5, column=0, sticky="w", pady=(12, 0))
        ttk.Entry(f, textvariable=self.v["cl_dir"], width=40).grid(row=5, column=1, sticky="ew", pady=(12, 0))
        ttk.Button(f, text="Browse…", command=self._browse_logs).grid(row=5, column=2, padx=(4, 0), pady=(12, 0))
        ttk.Button(f, text="Open", command=self._open_logs).grid(row=5, column=3, padx=(4, 0), pady=(12, 0))
        ttk.Label(f, text=f"Leave empty to use {changelog.default_log_dir()}", style="Muted.TLabel",
                  wraplength=420, justify="left").grid(row=6, column=1, columnspan=3, sticky="w")
        ttk.Label(f, style="Muted.TLabel", wraplength=520, justify="left",
                  text="Logs cover your own and guest workspaces and list pages, databases and notes that were "
                       "added, renamed, edited or removed, and who made each change when Notion shares it. File "
                       "names show the workspace and the time, e.g. “Change log - Acme Corp (guest) - 2026-10-08 "
                       "14-32-05.md”. The first refresh of a workspace records a starting point.").grid(
            row=7, column=0, columnspan=4, sticky="w", pady=(12, 0))
        if view_change_logs:
            ttk.Button(f, text="View change logs…", command=view_change_logs).grid(
                row=8, column=0, columnspan=2, sticky="w", pady=(12, 0))
        f.columnconfigure(1, weight=1)
        return f

    def _offline(self, parent, offline_info, clear_offline) -> ttk.Frame:
        f = ttk.Frame(parent, padding=12)
        ttk.Checkbutton(f, text="Keep a copy of what I open, to read it without a connection",
                        variable=self.v["off_enabled"], command=self._sync_offline).pack(anchor="w")
        self.off_contents_box = ttk.Checkbutton(
            f, text="Also save every note's page content when a page or database loads (slower, uses more space)",
            variable=self.v["off_contents"])
        self.off_contents_box.pack(anchor="w", pady=(4, 0))
        ttk.Label(f, style="Muted.TLabel", wraplength=520, justify="left",
                  text="Copies are kept in a local SQLite database, per account. When Notion cannot be reached, "
                       "the app opens them instead (the title says “saved copy”). Press F5 to reconnect. Change "
                       "logs are only written while online.").pack(anchor="w", pady=(12, 0))
        self._offline_info = offline_info
        self.off_info = ttk.Label(f, wraplength=520, justify="left")
        self.off_info.pack(anchor="w", pady=(12, 0))
        if clear_offline:
            ttk.Button(f, text="Delete all offline copies…", command=lambda: self._confirm(
                "Delete every saved copy (all accounts) from this computer?",
                lambda: (clear_offline(), self._refresh_offline()))).pack(anchor="w", pady=(12, 0))
        self._refresh_offline()
        return f

    def _refresh_offline(self) -> None:
        self.off_info.configure(text=self._offline_info() if self._offline_info else "")

    def _sync_offline(self) -> None:
        self.off_contents_box.state(["!disabled"] if self.v["off_enabled"].get() else ["disabled"])

    # ------------------------------------------------------------- values
    def set_values(self, p: Preferences) -> None:
        v, e = self.v, p.export_options
        v["reopen"].set(p.reopen_last_feed)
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
        v["remember_sign_in"].set(p.remember_sign_in)
        v["auto_sign_in"].set(p.auto_sign_in)
        v["login_method"].set(_label(METHODS, p.login_method))
        v["clear_browser"].set(p.clear_browser_on_sign_out)
        v["cl_enabled"].set(p.changelog_enabled)
        v["cl_feeds"].set(p.changelog_feeds)
        v["cl_rows"].set(p.changelog_rows)
        v["cl_contents"].set(p.changelog_contents)
        v["cl_always"].set(p.changelog_always)
        v["cl_dir"].set(p.changelog_dir)
        v["off_enabled"].set(p.offline_enabled)
        v["off_contents"].set(p.offline_contents)
        self._sync_offline()
        self._sync_hover()
        self._sync_remember()

    def values(self) -> Preferences:
        v = self.v
        theme = next((k for k, label in themes.CHOICES if label == v["theme"].get()), themes.SYSTEM)
        export = ExportOptions(fmt=_value(FORMATS, v["fmt"].get()), per_entry=_value(LAYOUTS, v["layout"].get()),
                               checked_only=_value(SCOPES, v["scope"].get()), include_properties=v["props"].get(),
                               include_body=v["body"].get(), interpret_markdown=v["export_md"].get())
        return replace(self._base, reopen_last_feed=v["reopen"].get(), recent_limit=_int(v["recent_limit"], 15),
                       theme=theme, preview_font_size=_int(v["font_size"], 10),
                       interpret_markdown=v["markdown"].get(), hover_preview=v["hover"].get(),
                       hover_delay_ms=_int(v["hover_delay"], 600), export_options=export,
                       export_dir=v["export_dir"].get().strip(),
                       remember_sign_in=v["remember_sign_in"].get(), auto_sign_in=v["auto_sign_in"].get(),
                       login_method=_value(METHODS, v["login_method"].get()),
                       clear_browser_on_sign_out=v["clear_browser"].get(),
                       changelog_enabled=v["cl_enabled"].get(), changelog_feeds=v["cl_feeds"].get(),
                       changelog_rows=v["cl_rows"].get(), changelog_always=v["cl_always"].get(),
                       changelog_contents=v["cl_contents"].get(),
                       changelog_dir=v["cl_dir"].get().strip(),
                       offline_enabled=v["off_enabled"].get(), offline_contents=v["off_contents"].get()).normalized()

    # ------------------------------------------------------------ actions
    def _sync_hover(self) -> None:
        self.delay_box.state(["!disabled"] if self.v["hover"].get() else ["disabled"])

    def _browse(self) -> None:
        folder = filedialog.askdirectory(parent=self, initialdir=self.v["export_dir"].get() or None,
                                         title="Default export folder")
        if folder:
            self.v["export_dir"].set(folder)

    def _log_folder(self):
        return replace(self._base, changelog_dir=self.v["cl_dir"].get().strip()).changelog_folder

    def _browse_logs(self) -> None:
        folder = filedialog.askdirectory(parent=self, initialdir=str(self._log_folder()), title="Change log folder")
        if folder:
            self.v["cl_dir"].set(folder)

    def _open_logs(self) -> None:
        import os
        import webbrowser
        folder = self._log_folder()
        folder.mkdir(parents=True, exist_ok=True)
        if hasattr(os, "startfile"):
            os.startfile(str(folder))  # type: ignore[attr-defined]
        else:
            webbrowser.open(folder.as_uri())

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
