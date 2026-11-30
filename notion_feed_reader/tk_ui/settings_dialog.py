"""Settings dialog (Tkinter edition): sections listed on the left, each page a title and cards of settings."""
from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Optional

import webbrowser

from notion_feed_reader import __version__, avatar, changelog, images, themes, updates
from notion_feed_reader.export import ExportOptions
from notion_feed_reader.preferences import LIMITS, LOGIN_METHODS, Preferences
from notion_feed_reader.settings_pages import PAGES
from notion_feed_reader.tk_ui import theming
from notion_feed_reader.tk_ui.dialogs import _Modal
from notion_feed_reader.tk_ui.note_cards import _round_rect

FORMATS = [("Markdown (.md)", "markdown"), ("HTML (.html)", "html"), ("Word document (.docx)", "docx")]
LAYOUTS = [("One combined document", False), ("One file per note + index", True)]
SCOPES = [("Ticked notes", True), ("All notes shown", False)]
THEME_LABELS = dict(themes.CHOICES)
METHODS = [(label, key) for key, label in LOGIN_METHODS]  # (label, value) like the lists above
PICTURES = [(label, key) for key, label in avatar.SOURCES]
CHECKS = [(label, key) for key, label in updates.CHECKS]
ACTIONS = [(label, key) for key, label in updates.ACTIONS]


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
                 check_updates: Optional[Callable[[], None]] = None,
                 tab: str = "", icons=None) -> None:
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
            "clear_browser": tk.BooleanVar(), "avatar": tk.StringVar(),
            "cl_enabled": tk.BooleanVar(), "cl_feeds": tk.BooleanVar(), "cl_rows": tk.BooleanVar(),
            "cl_always": tk.BooleanVar(), "cl_dir": tk.StringVar(), "cl_contents": tk.BooleanVar(),
            "off_enabled": tk.BooleanVar(), "off_contents": tk.BooleanVar(),
            "upd_check": tk.StringVar(), "upd_action": tk.StringVar(),
        }
        self._skipped = prefs.update_skipped
        self.icons = icons
        self.body.configure(padding=0)
        main = ttk.Frame(self.body, style="Surface.TFrame")
        main.pack(fill="both", expand=True)

        # Section list on the left; the pages are a notebook without visible tabs.
        side = ttk.Frame(main, padding=(12, 18, 12, 12), style="SettingsSide.TFrame")
        side.pack(side="left", fill="y")
        ttk.Separator(main, orient="vertical").pack(side="left", fill="y")
        ttk.Label(side, text="Settings", style="SettingsHeading.TLabel").pack(anchor="w", padx=8, pady=(0, 12))
        self.page_var = tk.IntVar(value=0)
        self.notebook = notebook = ttk.Notebook(main, style="Pages.TNotebook")
        notebook.pack(side="left", fill="both", expand=True)
        builders = {
            "General": lambda f: self._general(f, clear_recent, clear_filters, open_data_folder),
            "Account": self._account, "Appearance": self._appearance, "Export": self._export,
            "Change log": lambda f: self._changelog(f, view_change_logs),
            "Offline": lambda f: self._offline(f, offline_info, clear_offline),
            "Updates": lambda f: self._updates(f, check_updates),
        }
        for n, (name, subtitle, icon) in enumerate(PAGES):
            page = ttk.Frame(notebook, padding=(28, 22, 28, 18), style="Surface.TFrame")
            ttk.Label(page, text=name, style="SettingsTitle.TLabel").pack(anchor="w")
            ttk.Label(page, text=subtitle, style="Surface.TLabel").pack(anchor="w", pady=(2, 8))
            builders[name](page)
            notebook.add(page, text=name)
            b = ttk.Radiobutton(side, text="  " + name, value=n, variable=self.page_var,
                                style="SettingsNav.Toolbutton", command=lambda i=n: notebook.select(i))
            if icons is not None:
                icons.bind(b, icon, "muted", disabled=None, selected="accent")
            b.pack(fill="x", pady=1)
        notebook.bind("<<NotebookTabChanged>>", lambda _e: self.page_var.set(notebook.index("current")))
        for i in range(notebook.index("end")):
            if notebook.tab(i, "text") == tab:
                notebook.select(i)

        ttk.Separator(self.body, orient="horizontal").pack(fill="x")
        buttons = ttk.Frame(self.body, padding=(14, 10), style="Footer.TFrame")
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Restore defaults", style="Link.TButton", cursor="hand2",
                   command=lambda: self.set_values(Preferences())).pack(side="left")
        ttk.Button(buttons, text="OK", command=self._ok, default="active", style="Accent.TButton",
                   width=8).pack(side="right")
        ttk.Button(buttons, text="Apply", command=self._apply).pack(side="right", padx=6)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda _e: self.destroy())
        self.set_values(prefs)
        self._place()

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _card(parent, title: str) -> ttk.Labelframe:
        """A rounded-looking card of related settings on the white page."""
        card = ttk.Labelframe(parent, text=title, padding=(14, 8, 14, 12), style="Card.TLabelframe")
        card.pack(fill="x", pady=(10, 0))
        return card

    @staticmethod
    def _check(parent, text: str, var: tk.Variable, **kw) -> ttk.Checkbutton:
        return ttk.Checkbutton(parent, text=text, variable=var, style="Surface.TCheckbutton", **kw)

    @staticmethod
    def _text(parent, text: str = "", muted: bool = False, **kw) -> ttk.Label:
        return ttk.Label(parent, text=text, style="Surface.TLabel" if muted else "SurfaceText.TLabel", **kw)

    # --------------------------------------------------------------- tabs
    def _general(self, page, clear_recent, clear_filters, open_data_folder) -> None:
        start = self._card(page, "Start-up and Recent")
        self._check(start, "Reopen what I was viewing last time (otherwise the app starts on an empty page)",
                    self.v["reopen"]).grid(row=0, column=0, columnspan=2, sticky="w")
        self._text(start, "Recent list keeps").grid(row=1, column=0, sticky="w", pady=(10, 0))
        row = ttk.Frame(start, style="Surface.TFrame")
        row.grid(row=1, column=1, sticky="w", pady=(10, 0), padx=(12, 0))
        ttk.Spinbox(row, from_=LIMITS["recent_limit"][0], to=LIMITS["recent_limit"][1], width=5,
                    textvariable=self.v["recent_limit"]).pack(side="left")
        self._text(row, "items (pinned items are always kept)", muted=True).pack(side="left", padx=6)

        data = self._card(page, "Saved data")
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

    def _account(self, page) -> None:
        account = self._card(page, "Signed in")
        self.account_label = self._text(account, justify="left", wraplength=480)
        self.account_label.pack(anchor="w")
        row = ttk.Frame(account, style="Surface.TFrame")
        row.pack(anchor="w", pady=(10, 0))
        self.sign_in_btn = ttk.Button(row, text="Sign in…", command=self._do_sign_in)
        self.sign_in_btn.pack(side="left")
        self.sign_out_btn = ttk.Button(row, text="Sign out", command=self._do_sign_out)
        self.sign_out_btn.pack(side="left", padx=6)

        picture = self._card(page, "Profile picture")
        prow = ttk.Frame(picture, style="Surface.TFrame")
        prow.pack(anchor="w")
        self._text(prow, "Show in the sidebar").pack(side="left")
        ttk.Combobox(prow, textvariable=self.v["avatar"], state="readonly", width=30,
                     values=[label for label, _ in PICTURES]).pack(side="left", padx=10)
        self.avatar_choose = ttk.Button(prow, text="Choose picture…", command=self._choose_picture)
        self.avatar_name = self._text(picture, "", muted=True)
        self.avatar_hint = self._text(
            picture, "Your Notion profile photo is fetched each time you sign in; without one (or offline) your "
                     "initials are shown. A picture you choose is copied into the app's data folder.",
            muted=True, wraplength=480, justify="left")
        self.avatar_hint.pack(anchor="w", pady=(10, 0))
        self.v["avatar"].trace_add("write", lambda *_: self._picture_changed())
        self._picture_changed()

        options = self._card(page, "Sign-in options")
        self._check(options, "Keep me signed in on this computer (Windows Credential Manager)",
                    self.v["remember_sign_in"], command=self._sync_remember).pack(anchor="w")
        self.auto_box = self._check(options, "Sign in automatically when the app starts", self.v["auto_sign_in"])
        self.auto_box.pack(anchor="w", pady=(6, 0))
        method_row = ttk.Frame(options, style="Surface.TFrame")
        method_row.pack(anchor="w", pady=(10, 0))
        self._text(method_row, "Sign-in window opens on").pack(side="left")
        ttk.Combobox(method_row, textvariable=self.v["login_method"], state="readonly", width=34,
                     values=[label for label, _ in METHODS]).pack(side="left", padx=10)
        self._check(options, "Signing out also clears the Notion login in the sign-in window",
                    self.v["clear_browser"]).pack(anchor="w", pady=(10, 0))
        self._text(options, "Turning off “Keep me signed in” removes the saved sign-in when you press Apply; "
                            "you stay signed in until the app closes.", muted=True, wraplength=480,
                   justify="left").pack(anchor="w", pady=(10, 0))
        self.refresh_account()

    def _picture_changed(self) -> None:
        own = _value(PICTURES, self.v["avatar"].get()) == "file"
        if own:
            self.avatar_choose.pack(side="left")
            name = Path(self._avatar_file).name if getattr(self, "_avatar_file", "") else ""
            self.avatar_name.configure(text=f"Chosen: {name}" if name else
                                       "No picture chosen yet: press Choose picture…")
            self.avatar_name.pack(anchor="w", pady=(6, 0), before=self.avatar_hint)
        else:
            self.avatar_choose.pack_forget()
            self.avatar_name.pack_forget()

    def _choose_picture(self) -> None:
        path = filedialog.askopenfilename(parent=self, title="Profile picture",
                                          filetypes=[("Pictures", " ".join(avatar.PICTURE_PATTERNS))])
        if not path:
            return
        try:
            self._avatar_file = avatar.keep_picture(path)
        except (images.ImageError, OSError) as exc:
            messagebox.showwarning("Profile picture", str(exc), parent=self)
            return
        self._picture_changed()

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

    def _appearance(self, page) -> None:
        theme_card = self._card(page, "Theme")
        self.theme_picker = ThemePicker(theme_card, self.v["theme"])
        self.theme_picker.pack(anchor="w")
        reading = self._card(page, "Reading")
        self._text(reading, "Text size").grid(row=0, column=0, sticky="w")
        size = ttk.Frame(reading, style="Surface.TFrame")
        size.grid(row=0, column=1, sticky="w", padx=(12, 0))
        ttk.Spinbox(size, from_=LIMITS["preview_font_size"][0], to=LIMITS["preview_font_size"][1], width=5,
                    textvariable=self.v["font_size"]).pack(side="left")
        self._text(size, "pt", muted=True).pack(side="left", padx=4)
        self._check(reading, "Format Markdown typed into Notion (## headings, - lists, **bold**…)",
                    self.v["markdown"]).grid(row=1, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self._check(reading, "Preview notes and pages on hover", self.v["hover"],
                    command=self._sync_hover).grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self._text(reading, "Hover delay").grid(row=3, column=0, sticky="w", pady=(10, 0))
        delay = ttk.Frame(reading, style="Surface.TFrame")
        delay.grid(row=3, column=1, sticky="w", pady=(10, 0), padx=(12, 0))
        self.delay_box = ttk.Spinbox(delay, from_=LIMITS["hover_delay_ms"][0], to=LIMITS["hover_delay_ms"][1],
                                     increment=100, width=6, textvariable=self.v["hover_delay"])
        self.delay_box.pack(side="left")
        self._text(delay, "ms", muted=True).pack(side="left", padx=4)

    def _export(self, page) -> None:
        f = self._card(page, "File")
        for r, (label, var, options) in enumerate((("Format", "fmt", FORMATS), ("Layout", "layout", LAYOUTS),
                                                   ("Export", "scope", SCOPES))):
            self._text(f, label).grid(row=r, column=0, sticky="w", pady=(0 if r == 0 else 8, 0))
            ttk.Combobox(f, textvariable=self.v[var], state="readonly", width=34,
                         values=[o[0] for o in options]).grid(row=r, column=1, columnspan=2, sticky="w",
                                                              pady=(0 if r == 0 else 8, 0), padx=(12, 0))
        self._text(f, "Default folder").grid(row=3, column=0, sticky="w", pady=(10, 0))
        ttk.Entry(f, textvariable=self.v["export_dir"], width=34).grid(row=3, column=1, sticky="ew", pady=(10, 0),
                                                                       padx=(12, 0))
        ttk.Button(f, text="Browse…", command=self._browse).grid(row=3, column=2, padx=(6, 0), pady=(10, 0))
        self._text(f, "Leave empty to use Documents.", muted=True).grid(row=4, column=1, sticky="w", padx=(12, 0))
        f.columnconfigure(1, weight=1)
        content = self._card(page, "Content")
        for text, var in (("Include database properties", "props"), ("Include page content", "body"),
                          ("Format Markdown typed into Notion", "export_md")):
            self._check(content, text, self.v[var]).pack(anchor="w", pady=2)

    def _changelog(self, page, view_change_logs) -> None:
        when = self._card(page, "When to write a log")
        for text, var in (
                ("Write a change log when workspaces are refreshed (F5)", "cl_enabled"),
                ("Write a change log when a page or database is loaded or reloaded (Ctrl+R)", "cl_feeds"),
                ("Compare the notes inside databases, not only the list of pages", "cl_rows"),
                ("Compare each note's page content and log it in full when it changes", "cl_contents"),
                ("Write a log even when nothing changed", "cl_always")):
            self._check(when, text, self.v[var]).pack(anchor="w", pady=2)
        f = self._card(page, "Where")
        self._text(f, "Log folder").grid(row=0, column=0, sticky="w")
        ttk.Entry(f, textvariable=self.v["cl_dir"], width=40).grid(row=0, column=1, sticky="ew", padx=(12, 0))
        ttk.Button(f, text="Browse…", command=self._browse_logs).grid(row=0, column=2, padx=(6, 0))
        ttk.Button(f, text="Open", command=self._open_logs).grid(row=0, column=3, padx=(6, 0))
        self._text(f, f"Leave empty to use {changelog.default_log_dir()}", muted=True, wraplength=420,
                   justify="left").grid(row=1, column=1, columnspan=3, sticky="w", padx=(12, 0))
        self._text(f, "Logs cover your own and guest workspaces and list pages, databases and notes that were "
                      "added, renamed, edited or removed, and who made each change when Notion shares it. File "
                      "names show the workspace and the time, e.g. “Change log - Acme Corp (guest) - 2026-10-08 "
                      "14-32-05.md”. The first refresh of a workspace records a starting point.", muted=True,
                   wraplength=520, justify="left").grid(row=2, column=0, columnspan=4, sticky="w", pady=(10, 0))
        if view_change_logs:
            ttk.Button(f, text="View change logs…", command=view_change_logs).grid(
                row=3, column=0, columnspan=2, sticky="w", pady=(10, 0))
        f.columnconfigure(1, weight=1)

    def _offline(self, page, offline_info, clear_offline) -> None:
        keep = self._card(page, "Saved copies")
        self._check(keep, "Keep a copy of what I open, to read it without a connection", self.v["off_enabled"],
                    command=self._sync_offline).pack(anchor="w")
        self.off_contents_box = self._check(
            keep, "Also save every note's page content when a page or database loads (slower, uses more space)",
            self.v["off_contents"])
        self.off_contents_box.pack(anchor="w", pady=(6, 0))
        self._text(keep, "Copies are kept in a local SQLite database, per account. When Notion cannot be reached, "
                         "the app opens them instead (the title says “saved copy”). Press F5 to reconnect. Change "
                         "logs are only written while online.", muted=True, wraplength=520,
                   justify="left").pack(anchor="w", pady=(10, 0))
        stored = self._card(page, "On this computer")
        self._offline_info = offline_info
        self.off_info = self._text(stored, wraplength=520, justify="left")
        self.off_info.pack(anchor="w")
        if clear_offline:
            ttk.Button(stored, text="Delete all offline copies…", command=lambda: self._confirm(
                "Delete every saved copy (all accounts) from this computer?",
                lambda: (clear_offline(), self._refresh_offline()))).pack(anchor="w", pady=(10, 0))
        self._refresh_offline()

    def _updates(self, page, check_updates) -> None:
        when = self._card(page, "New versions")
        grid = ttk.Frame(when, style="Surface.TFrame")
        grid.pack(anchor="w", fill="x")
        for row, (label, key, choices) in enumerate((("Check for updates", "upd_check", CHECKS),
                                                     ("When there is one", "upd_action", ACTIONS))):
            self._text(grid, label).grid(row=row, column=0, sticky="w", pady=3)
            ttk.Combobox(grid, textvariable=self.v[key], state="readonly", width=46,
                         values=[c for c, _ in choices]).grid(row=row, column=1, sticky="w", padx=10, pady=3)
        self._text(when, "New versions come from the app's GitHub releases. Nothing about you or your Notion "
                         "account is sent. Installing closes the app, updates it and opens it again; your "
                         "settings, sign-in and saved notes are kept."
                         + ("" if updates.can_install() else
                            " This copy runs from the source code, so it shows new versions but cannot install "
                            "them."), muted=True, wraplength=520, justify="left").pack(anchor="w", pady=(10, 0))
        this = self._card(page, "This version")
        self.upd_info = self._text(this, wraplength=520, justify="left")
        self.upd_info.pack(anchor="w")
        row = ttk.Frame(this, style="Surface.TFrame")
        row.pack(anchor="w", pady=(10, 0))
        if check_updates:
            ttk.Button(row, text="Check for updates now",
                       command=lambda: (check_updates(), self._refresh_updates())).pack(side="left")
        self.upd_forget = ttk.Button(row, text="Stop skipping", command=self._forget_skipped)
        ttk.Button(row, text="Release notes", command=lambda: webbrowser.open(updates.RELEASES_PAGE)).pack(
            side="right", padx=(6, 0))
        self._refresh_updates()

    def _refresh_updates(self) -> None:
        lines = [f"You have version {__version__}.", updates.checked_text(self._base.update_last_check) + "."]
        if self._skipped:
            lines.append(f"Version {self._skipped} is skipped: you are not told about it.")
        self.upd_info.configure(text="\n".join(lines))
        if self._skipped:
            self.upd_forget.pack(side="left", padx=(6, 0))
        else:
            self.upd_forget.pack_forget()

    def _forget_skipped(self) -> None:
        self._skipped = ""
        self._refresh_updates()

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
        self._avatar_file = p.avatar_file
        v["avatar"].set(_label(PICTURES, p.avatar))
        v["cl_enabled"].set(p.changelog_enabled)
        v["cl_feeds"].set(p.changelog_feeds)
        v["cl_rows"].set(p.changelog_rows)
        v["cl_contents"].set(p.changelog_contents)
        v["cl_always"].set(p.changelog_always)
        v["cl_dir"].set(p.changelog_dir)
        v["off_enabled"].set(p.offline_enabled)
        v["off_contents"].set(p.offline_contents)
        v["upd_check"].set(_label(CHECKS, p.update_check))
        v["upd_action"].set(_label(ACTIONS, p.update_action))
        self._skipped = p.update_skipped
        if hasattr(self, "upd_info"):
            self._refresh_updates()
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
                       avatar=_value(PICTURES, v["avatar"].get()), avatar_file=self._avatar_file,
                       changelog_enabled=v["cl_enabled"].get(), changelog_feeds=v["cl_feeds"].get(),
                       changelog_rows=v["cl_rows"].get(), changelog_always=v["cl_always"].get(),
                       changelog_contents=v["cl_contents"].get(),
                       changelog_dir=v["cl_dir"].get().strip(),
                       offline_enabled=v["off_enabled"].get(), offline_contents=v["off_contents"].get(),
                       update_check=_value(CHECKS, v["upd_check"].get()),
                       update_action=_value(ACTIONS, v["upd_action"].get()),
                       update_skipped=self._skipped).normalized()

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


class ThemePicker(ttk.Frame):
    """Settings → Appearance: a small picture of the app in each theme; clicking one picks it.
    The choice is kept in ``var`` as the theme's label (like the old drop-down list)."""

    W, H = 138, 100

    def __init__(self, master, var: tk.StringVar, columns: int = 4) -> None:
        super().__init__(master, style="Surface.TFrame")
        self.var = var
        order = sorted(themes.CHOICES, key=lambda c: {themes.SYSTEM: 0, themes.EVERNOTE.key: 1}.get(c[0], 2))
        self.cards: dict[str, tk.Canvas] = {}
        self.hovered = ""
        for n, (key, label) in enumerate(order):
            c = tk.Canvas(self, width=self.W, height=self.H, highlightthickness=0, borderwidth=0, cursor="hand2",
                          takefocus=True)
            c.grid(row=n // columns, column=n % columns, padx=(0, 10), pady=(0, 10))
            c.bind("<Button-1>", lambda _e, lab=label: var.set(lab))
            c.bind("<space>", lambda _e, lab=label: var.set(lab))
            c.bind("<Enter>", lambda _e, k=key: self._hover(k))
            c.bind("<Leave>", lambda _e: self._hover(""))
            self.cards[key] = c
        self.labels = dict(themes.CHOICES)
        var.trace_add("write", lambda *_: self.redraw())
        self.redraw()

    def _hover(self, key: str) -> None:
        self.hovered = key
        self.redraw()

    def redraw(self) -> None:
        ui = theming.current()
        for key, c in self.cards.items():
            c.delete("all")
            c.configure(background=ui.surface)
            selected = self.labels[key] == self.var.get()
            outline = ui.accent if selected else (ui.strong_border if key == self.hovered else ui.border)
            _round_rect(c, 1, 1, self.W - 2, self.H - 2, 10, fill=ui.surface, outline=outline,
                        width=2 if selected else 1)
            if key == themes.SYSTEM:
                _preview(c, 9, 9, self.W - 9, self.H - 32, themes.EVERNOTE, right=themes.DARK)
            else:
                _preview(c, 9, 9, self.W - 9, self.H - 32, themes.THEMES[key])
            name = "System" if key == themes.SYSTEM else self.labels[key]
            c.create_text(11, self.H - 17, text=name, anchor="w", fill=ui.text, font=(theming.ui_family(), 9))
            if selected:
                x, y = self.W - 20, self.H - 17
                c.create_oval(x - 8, y - 8, x + 8, y + 8, fill=ui.accent, outline="")
                c.create_line(x - 4, y, x - 1, y + 3, x + 4, y - 3, fill=ui.accent_text, width=2,
                              capstyle="round", joinstyle="round")


def _preview(c: tk.Canvas, x0: int, y0: int, x1: int, y1: int, t, right=None) -> None:
    """A tiny picture of the app: sidebar, note list with a selected card, a page with an accent button."""
    w, h = x1 - x0, y1 - y0
    side, lst = x0 + w * 0.22, x0 + w * 0.52
    c.create_rectangle(x0, y0, side, y1, fill=t.side_bg, outline="")
    c.create_rectangle(side, y0, lst, y1, fill=t.list_bg, outline="")
    c.create_rectangle(lst, y0, x1, y1, fill=t.surface, outline="")
    if right is not None:
        c.create_rectangle((lst + x1) / 2, y0, x1, y1, fill=right.surface, outline="")
    c.create_line(lst, y0, lst, y1, fill=t.border)
    for i in range(3):
        c.create_rectangle(x0 + 4, y0 + 7 + i * 8, side - 5, y0 + 9 + i * 8, fill=t.side_muted, outline="")
    c.create_rectangle(side + 4, y0 + 5, lst - 4, y0 + 18, fill=t.surface, outline=t.accent)
    c.create_rectangle(side + 4, y0 + 23, side + (lst - side) * 0.7, y0 + 26, fill=t.muted, outline="")
    ink = t.text if right is None else t.muted
    c.create_rectangle(lst + 6, y0 + 7, lst + (x1 - lst) * 0.75, y0 + 11, fill=ink, outline="")
    c.create_rectangle(lst + 6, y0 + 16, lst + (x1 - lst) * 0.55, y0 + 19, fill=t.muted, outline="")
    c.create_rectangle(lst + 6, y1 - 12, lst + (x1 - lst) * 0.4, y1 - 5, fill=t.accent, outline="")
    c.create_rectangle(x0, y0, x1, y1, outline=t.border if t.dark else "#e3e6ea")


def _label(options, value) -> str:
    return next((label for label, v in options if v == value), options[0][0])


def _value(options, label):
    return next((v for lab, v in options if lab == label), options[0][1])


def _int(var: tk.Variable, default: int) -> int:
    try:
        return int(var.get())
    except (tk.TclError, ValueError):
        return default
