"""Tkinter edition of Notion Notes Reader.

Same features as the PyQt6 edition, using only the standard library GUI.
Notion access, export and credential storage are shared with that edition.
"""
from __future__ import annotations

import html
import itertools
import threading
import os
import sys
import tkinter as tk
import webbrowser
from dataclasses import asdict
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont
from typing import Optional

from notion_feed_reader import APP_NAME, __version__, auth, avatar, changelog, feed_view, themes
from notion_feed_reader.errors import log_dir, log_exception
from notion_feed_reader.export import FORMATS, run_export, safe_filename

SAVE_TYPES = {"markdown": ("Markdown", "*.md"), "html": ("HTML", "*.html *.htm"),
              "docx": ("Word document", "*.docx")}
from notion_feed_reader.feed_view import HOVER_MAX_BLOCKS, START_HINT, START_TITLE, display_entry, filters_from_json, filters_to_json
from notion_feed_reader.models import Block, Entry, Feed, RichText, TreeNode
from notion_feed_reader.notion import AuthError, NetworkError
from notion_feed_reader.offline import CachedSource, open_store
from notion_feed_reader.notion.ids import extract_id, page_url
from notion_feed_reader.preferences import Preferences
from notion_feed_reader.recent import UNKNOWN_WORKSPACE, RecentList, short_time
from notion_feed_reader.resources import ICON_ICO, icon_pngs, set_hires_window_icon, set_windows_app_id
from notion_feed_reader.tk_ui.about_window import AboutWindow
from notion_feed_reader.tk_ui.changelog_window import ChangeLogWindow
from notion_feed_reader.tk_ui.note_cards import CardList
from notion_feed_reader.tk_ui.updates_ui import UpdateBanner, UpdateController
from notion_feed_reader.tk_ui.note_editor import NoteEditorPanel, _tooltip
from notion_feed_reader.notes import Permission, can_manage, card_labels, card_parts, delete_question, notes_word
from notion_feed_reader.tk_ui.manage_window import ManageNotesWindow, SetFieldDialog
from notion_feed_reader.tk_ui.dialogs import ExportDialog, ProgressDialog
from notion_feed_reader.tk_ui.filter_panel import FilterPanel
from notion_feed_reader.tk_ui import edit_menu, theming
from notion_feed_reader.tk_ui.icons import Icons
from notion_feed_reader.tk_ui.tk_images import TkImageLoader
from notion_feed_reader.tk_ui.guide_window import GuideWindow
from notion_feed_reader.tk_ui.offline_window import OfflineWindow, size_text
from notion_feed_reader.tk_ui.hover import HoverController
from notion_feed_reader.tk_ui.settings_dialog import SettingsDialog
from notion_feed_reader.tk_ui.login import LoginDialog, clear_browser_session
from notion_feed_reader.tk_ui.preview import PreviewRenderer
from notion_feed_reader.tk_ui.settings import Settings
from notion_feed_reader.tk_ui.tasks import SOURCE_LOCK, Task, TaskRunner

TICK_ON, TICK_OFF = "☑", "☐"
URL_HINT = "Paste a Notion page or database link…"
FILTER_HINT = "Filter by any column (version, date, title…)"
WINDOW_SIZE = "1400x860"  # on first start, and after View > Reset layout
NODE_ICONS = {"workspace": "workspace", "teamspace": "teamspace", "page": "page", "database": "database"}
NODE_EMOJI = {"workspace": "🏢", "teamspace": "👥", "page": "📄", "database": "🗃"}  # hover titles



def _shorten(text: str, label: ttk.Label, width: int) -> str:
    """``text`` shortened in the middle with … so it fits ``width`` pixels in ``label``'s font."""
    from tkinter import font as tkfont
    try:
        f = tkfont.Font(font=ttk.Style(label).lookup(str(label.cget("style")) or "TLabel", "font") or "TkDefaultFont")
    except tk.TclError:
        return text
    if f.measure(text) <= width:
        return text
    keep = len(text)
    while keep > 4:
        keep -= 1
        short = text[:(keep + 1) // 2] + "…" + text[len(text) - keep // 2:]
        if f.measure(short) <= width:
            return short
    return text[:4] + "…"

class App:
    def __init__(self, root: tk.Tk, settings: Optional[Settings] = None) -> None:
        self.root = root
        self.settings = settings or Settings()
        self.runner = TaskRunner(root)
        self.source = None
        self.creds: Optional[auth.Credentials] = None
        self.account_name = ""
        self.feed: Optional[Feed] = None
        self.changelog_task: Optional[Task] = None      # change-log check running after a refresh
        self.changelog_window: Optional[ChangeLogWindow] = None
        self.feedlog_lock = threading.Lock()  # one feed change-log check at a time (same snapshot files)
        self.offline_store = open_store(log_dir())       # offline library (SQLite)
        self.offline_task: Optional[Task] = None         # "Save for offline use" download
        self.feed_permission: Optional[Permission] = None  # may this account add/edit notes in the feed?
        self._permission_feed_id: Optional[str] = None
        self.select_after_load = ""                      # note to select once the feed reloads (after saving)
        self.edit_when_loaded = ""                       # note to open in the editor once its content loads
        self.copy_when_loaded = ""                       # note to duplicate once its content loads
        self.manage_window: Optional[ManageNotesWindow] = None
        self.notion_photo: Optional[bytes] = None        # your Notion profile photo, fetched after signing in
        self.checked: set[str] = set()
        self.shown: list[Entry] = []
        self.sort_column = 0
        self.sort_desc = True
        self.loading_bodies: set = set()  # in-flight loads: id(entry) for entries, page id for tree previews
        self.tree_nodes: dict[str, TreeNode] = {}
        self.page_previews: dict[str, list] = {}  # page id -> blocks, for workspace-tree hover
        self._iid = itertools.count()
        self.prefs = Preferences.load(self.settings.get)
        self.export_options = self.prefs.export_options
        self.markdown_var = tk.BooleanVar(value=self.prefs.interpret_markdown)
        self.sidebar_var = tk.BooleanVar(value=bool(self.settings.get("sidebar_visible", True)))
        self.hover_var = tk.BooleanVar(value=self.prefs.hover_preview)
        self.theme_var = tk.StringVar(value=self.prefs.theme)
        self._system_dark = themes.windows_prefers_dark()
        theming.apply(root, themes.resolve(self.theme_var.get(), self._system_dark))
        self.icons = Icons(root)
        self.icons.refresh(theming.current())
        theming.set_icons(self.icons)
        self.tree_icons: dict[tuple[str, str], str] = {}  # (tree name, item id) -> icon shown beside it

        root.title(f"{APP_NAME} {__version__} (Tkinter)")
        root.geometry(self.settings.get("geometry", WINDOW_SIZE))
        root.minsize(900, 560)
        root.protocol("WM_DELETE_WINDOW", self.close)

        self._build_menu()
        self._build_body()
        self._build_statusbar()
        self.update_banner = UpdateBanner(self.root, before=lambda: self.panes)
        self.updater = UpdateController(self.root, self.update_banner, get_prefs=lambda: self.prefs,
                                        save_prefs=self._save_prefs, quit_app=self.close, runner=self.runner,
                                        status=self.show_status)
        self._set_signed_in(False)

        self.hover = HoverController(root, self._hover_content)
        self.hover.enabled = self.hover_var.get()
        self.hover.delay_ms = self.prefs.hover_delay_ms
        self.hover.popup.interpret_markdown = self.markdown_var.get()
        self.hover.popup.renderer.set_base_size(self.prefs.preview_font_size)
        self.hover.watch(self.table, self._table_hover_key)
        self.hover.watch(self.ws_tree, self._tree_hover_key)
        self.hover.watch(self.guest_tree, self._tree_hover_key)
        # Right-click Cut/Copy/Paste/Select All (and Ctrl+A) for every text field, dialogs included.
        edit_menu.install(root)

        # Dialogs get a title bar matching the theme when they appear.
        root.bind_class("Toplevel", "<Map>", lambda e: theming.set_title_bar(e.widget), add="+")
        root.bind("<Map>", lambda e: theming.set_title_bar(root) if e.widget is root else None, add="+")
        self.apply_theme()
        self.root.after(3000, self._follow_system_theme)

    # ---------------------------------------------------------------- themes
    def set_theme(self, key: str) -> None:
        self.theme_var.set(key)
        self.settings.set("theme", key)
        self.prefs.theme = key
        self.apply_theme()

    def apply_theme(self) -> None:
        theme = themes.resolve(self.theme_var.get(), self._system_dark)
        theming.apply(self.root, theme)
        self.icons.refresh(theme)
        self._refresh_tree_icons()
        for menu in getattr(self, "bar_menus", []):
            theming.style_menu(menu, theme)
        if hasattr(self, "access_label"):
            self._update_note_buttons()
        self.table.tag_configure("odd", background=theme.alt_row)
        self.renderer.apply_theme(theme)
        self.hover.popup.apply_theme(theme)
        if hasattr(self, "avatar"):
            self._show_account(*getattr(self, "_account_shown", ("", "")))
        if hasattr(self, "cards"):
            self.cards.redraw()
            self.editor.apply_theme()
        entry = self._current_entry()
        if entry:
            self._show_entry(entry)

    def _follow_system_theme(self) -> None:
        """While 'System' is selected, switch when Windows changes between light and dark."""
        try:
            if self.theme_var.get() == themes.SYSTEM:
                dark = themes.windows_prefers_dark()
                if dark != self._system_dark:
                    self._system_dark = dark
                    self.apply_theme()
            self.root.after(3000, self._follow_system_theme)
        except tk.TclError:
            pass  # window closed

    # ------------------------------------------------------------------ build
    def _build_menu(self) -> None:
        # Windows draws Tk's native menu bar itself and ignores colours, so it would stay
        # white under a themed title bar. A ttk menu bar follows the theme instead.
        menubar = self.root
        self.file_menu = tk.Menu(menubar, tearoff=False)
        self.file_menu.add_command(label="Sign in…", command=self.sign_in)
        self.file_menu.add_command(label="Sign out", command=self.sign_out)
        self.file_menu.add_command(label="Account & login options…", command=lambda: self.open_settings("Account"))
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Export…", accelerator="Ctrl+E", command=self.export)
        self.file_menu.add_command(label="New note", accelerator="Ctrl+N", command=self.new_note)
        self.file_menu.add_command(label="Edit note", accelerator="F2", command=self.edit_note)
        self.file_menu.add_command(label="Duplicate note", command=lambda: self.duplicate_note())
        self.file_menu.add_command(label="Delete notes…", command=lambda: self.delete_notes())
        self.file_menu.add_command(label="Set a field…", command=lambda: self.set_field_on())
        self.file_menu.add_command(label="Manage notes…", accelerator="Ctrl+Shift+M", command=self.open_manage_notes)
        self.file_menu.add_command(label="Save for offline use", accelerator="Ctrl+Shift+S",
                                   command=lambda: self.save_for_offline())
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Settings…", accelerator="Ctrl+,", command=self.open_settings)
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Exit", accelerator="Ctrl+Q", command=self.close)
        view_menu = tk.Menu(menubar, tearoff=False)
        view_menu.add_command(label="Refresh workspaces", accelerator="F5", command=self.refresh_workspaces)
        view_menu.add_command(label="Reload feed", accelerator="Ctrl+R", command=self.reload_feed)
        view_menu.add_separator()
        view_menu.add_checkbutton(label="Show sidebar", accelerator="Ctrl+\\", variable=self.sidebar_var,
                                  command=self._apply_sidebar)
        view_menu.add_command(label="Reset layout", command=self.reset_layout)
        view_menu.add_separator()
        view_menu.add_command(label="Change logs…", accelerator="Ctrl+L", command=self.open_change_logs)
        view_menu.add_command(label="Offline library…", accelerator="Ctrl+Shift+O",
                              command=self.open_offline_library)
        view_menu.add_separator()
        view_menu.add_checkbutton(label="Format Markdown typed in Notion text", variable=self.markdown_var,
                                  command=self._on_markdown_toggled)
        view_menu.add_checkbutton(label="Preview on hover", variable=self.hover_var,
                                  command=self._on_hover_toggled)
        view_menu.add_separator()
        theme_menu = tk.Menu(view_menu, tearoff=False)
        for key, label in themes.CHOICES:
            theme_menu.add_radiobutton(label=label, value=key, variable=self.theme_var,
                                       command=lambda k=key: self.set_theme(k))
            if key == themes.SYSTEM:
                theme_menu.add_separator()
        view_menu.add_cascade(label="Theme", menu=theme_menu)
        help_menu = tk.Menu(menubar, tearoff=False)
        help_menu.add_command(label="Getting started guide", accelerator="F1", command=self.open_guide)
        help_menu.add_command(label="Check for updates…", command=lambda: self.updater.check(True))
        help_menu.add_separator()
        help_menu.add_command(label="About", command=self._about)

        bar = ttk.Frame(self.root, style="Menubar.TFrame")
        bar.pack(side="top", fill="x")
        self.menu_buttons: dict[str, ttk.Menubutton] = {}
        for label, menu, key in (("File", self.file_menu, "f"), ("View", view_menu, "v"), ("Help", help_menu, "h")):
            mb = ttk.Menubutton(bar, text=label, menu=menu, underline=0, style="Menubar.TMenubutton",
                                width=len(label))  # clam would otherwise force a wide minimum
            mb.pack(side="left")
            self.menu_buttons[label] = mb
            self.root.bind_all(f"<Alt-{key}>", lambda _e, b=mb, m=menu: self._post_menu(b, m))
        self.root.bind_all("<Control-e>", lambda _e: self.export())
        self.root.bind_all("<Control-comma>", lambda _e: self.open_settings())
        self.root.bind_all("<Control-q>", lambda _e: self.close())
        self.root.bind_all("<Control-r>", lambda _e: self.reload_feed())
        self.root.bind_all("<Control-l>", lambda _e: self.open_change_logs())
        self.root.bind_all("<Control-n>", lambda _e: self.new_note())
        self.root.bind_all("<F2>", lambda _e: self.edit_note())
        self.root.bind_all("<Control-S>", lambda _e: self.save_for_offline())  # Ctrl+Shift+S
        self.root.bind_all("<Control-O>", lambda _e: self.open_offline_library())  # Ctrl+Shift+O
        self.root.bind_all("<Control-M>", lambda _e: self.open_manage_notes())  # Ctrl+Shift+M
        self.root.bind_all("<F5>", lambda _e: self.refresh_workspaces())
        self.root.bind_all("<Control-backslash>", lambda _e: self.toggle_sidebar())
        self.root.bind_all("<F1>", lambda _e: self.open_guide())

    def _post_menu(self, button: ttk.Menubutton, menu: tk.Menu) -> str:
        """Open a menu bar menu from the keyboard (Alt+F, Alt+V, Alt+H)."""
        theming.style_menu(menu).tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())
        return "break"

    def _build_body(self) -> None:
        self.panes = panes = ttk.PanedWindow(self.root, orient="horizontal")
        panes.pack(side="top", fill="both", expand=True)
        self.sidebar_panel = self._build_workspace_panel(panes)
        panes.add(self.sidebar_panel, weight=0)
        panes.add(self._build_feed_panel(panes), weight=1)
        if not self.sidebar_var.get():
            panes.forget(self.sidebar_panel)

    def _build_workspace_panel(self, parent) -> ttk.Frame:
        f = ttk.Frame(parent, padding=(12, 14, 12, 10), width=300, style="Sidebar.TFrame")
        # Who is signed in, and the big New note button.
        account = ttk.Frame(f, style="Sidebar.TFrame")
        account.pack(fill="x", pady=(0, 10))
        self.avatar = tk.Canvas(account, width=32, height=32, highlightthickness=0, borderwidth=0)
        self.avatar.pack(side="left", padx=(0, 10))
        who = ttk.Frame(account, style="Sidebar.TFrame")
        who.pack(side="left", fill="x", expand=True)
        self.side_name = ttk.Label(who, text="Not signed in", style="SidebarName.TLabel")
        self.side_name.pack(anchor="w")
        self.side_email = ttk.Label(who, text="", style="SidebarMuted.TLabel")  # packed when there is one
        self.side_detail = ttk.Label(who, text="", style="SidebarMuted.TLabel")
        self.side_detail.pack(anchor="w")
        self.new_note_btn = ttk.Button(f, text=" New note", style="NewNote.TButton", command=self.new_note)
        self.icons.bind(self.new_note_btn, "plus", "accent_text", disabled="side_muted")
        self.new_note_btn.pack(fill="x", pady=(0, 10))
        self.new_note_btn.state(["disabled"])

        row = ttk.Frame(f, style="Sidebar.TFrame")
        row.pack(fill="x", pady=(0, 8))
        self.url_var = tk.StringVar()
        url_entry = ttk.Entry(row, textvariable=self.url_var, style="Sidebar.TEntry")
        url_entry.pack(side="left", fill="x", expand=True)
        url_entry.bind("<Return>", lambda _e: self.load_from_url())
        _placeholder(url_entry, self.url_var, URL_HINT, "Sidebar.TEntry", "SidebarHint.TEntry")
        ttk.Button(row, text="Load", width=6, style="Sidebar.TButton",
                   command=self.load_from_url).pack(side="left", padx=(6, 0))

        # Offline library, change logs and settings at the foot of the sidebar.
        nav = ttk.Frame(f, style="Sidebar.TFrame")
        nav.pack(side="bottom", fill="x", pady=(6, 0))
        for label, icon, command in (("Offline library", "offline", self.open_offline_library),
                                     ("Change logs", "history", self.open_change_logs),
                                     ("Settings", "settings", self.open_settings)):
            b = ttk.Button(nav, text="  " + label, style="Nav.TButton", command=command)
            self.icons.bind(b, icon, "side_muted", disabled=None)
            b.pack(fill="x")
        ttk.Label(f, wraplength=270, style="SidebarMuted.TLabel", justify="left", text=(
            "Double-click a page or database to load it. Guest workspaces show only the "
            "pages and databases shared with you."
        )).pack(side="bottom", anchor="w", pady=(6, 0))

        self.sidebar_sections = sections = ttk.PanedWindow(f, orient="vertical", style="Sidebar.TPanedwindow")
        sections.pack(fill="both", expand=True)

        # Recent: pages and databases you opened, grouped by workspace like the tree below.
        recent_frame = ttk.Frame(sections, style="Sidebar.TFrame")
        ttk.Label(recent_frame, text="RECENT", style="SidebarSection.TLabel").pack(anchor="w", padx=4)
        recent_box = ttk.Frame(recent_frame, style="Sidebar.TFrame")
        recent_box.pack(fill="both", expand=True, pady=(2, 8))
        self.recent_tree = ttk.Treeview(recent_box, show="tree", selectmode="browse", columns=("when",), height=3,
                                        style="Sidebar.Treeview")
        self.recent_tree.column("#0", stretch=True, width=200)
        self.recent_tree.column("when", width=70, stretch=False, anchor="e")
        rsb = ttk.Scrollbar(recent_box, orient="vertical", command=self.recent_tree.yview,
                            style="Sidebar.Vertical.TScrollbar")
        self.recent_tree.configure(yscrollcommand=theming.autohide(rsb))
        self.recent_tree.pack(side="left", fill="both", expand=True)
        self.recent_tree.bind("<Double-1>", self._on_recent_activate)
        self.recent_tree.bind("<Return>", self._on_recent_activate)
        self.recent_tree.bind("<Button-3>", self._recent_menu)
        self.recent = RecentList.from_json(self.settings.get("recent_sources", []), self.prefs.recent_limit)
        self.workspace_nodes: dict[str, TreeNode] = {}
        self._rebuild_recent()
        self.root.after(60_000, self._tick_recent)

        # Guest workspaces (other organisations' workspaces you were invited to) and your own workspaces.
        self.node_tree: dict[str, ttk.Treeview] = {}  # tree item -> the tree it lives in
        sections.add(recent_frame, weight=1)
        self.guest_tree, self.guest_refresh_btn = self._workspace_section(sections, "Guest workspaces", weight=2)
        self.ws_tree, self.refresh_btn = self._workspace_section(sections, "Workspaces", weight=1)
        return f

    def _workspace_section(self, sections: ttk.PanedWindow, title: str,
                           weight: int) -> tuple[ttk.Treeview, ttk.Button]:
        section = ttk.Frame(sections, style="Sidebar.TFrame")
        head = ttk.Frame(section, style="Sidebar.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text=title.upper(), style="SidebarSection.TLabel").pack(side="left", padx=4)
        # Refresh workspaces: a small button on the heading (also View menu, F5)
        refresh = ttk.Button(head, style="SidebarIcon.TButton", command=self.refresh_workspaces)
        self.icons.bind(refresh, "refresh", "side_muted", disabled="side_input")
        _tooltip(refresh, "Refresh workspaces: load the workspace lists again (F5)")
        refresh.pack(side="right", padx=(0, 4))
        refresh.state(["disabled"])
        frame = ttk.Frame(section, style="Sidebar.TFrame")
        frame.pack(fill="both", expand=True, pady=(2, 8))
        tree = ttk.Treeview(frame, show="tree", selectmode="browse", height=5, style="Sidebar.Treeview")
        sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview, style="Sidebar.Vertical.TScrollbar")
        tree.configure(yscrollcommand=theming.autohide(sb))
        tree.pack(side="left", fill="both", expand=True)
        tree.bind("<<TreeviewOpen>>", self._on_tree_open)
        tree.bind("<Double-1>", self._on_tree_activate)
        tree.bind("<Return>", self._on_tree_activate)
        tree.bind("<Button-3>", self._tree_menu)
        sections.add(section, weight=weight)
        return tree, refresh

    def _build_feed_panel(self, parent) -> ttk.PanedWindow:
        """Evernote-style: the note list (cards, or the table) in the middle, the open note on the right."""
        self.note_split = split = ttk.PanedWindow(parent, orient="horizontal")

        top = ttk.Frame(split, padding=(14, 10, 8, 4))
        title_row = ttk.Frame(top)
        title_row.pack(fill="x")
        # Hide or show the sidebar (also View menu, Ctrl+\).
        self.sidebar_btn = ttk.Button(title_row, style="Toolbutton", command=self.toggle_sidebar)
        self.icons.bind(self.sidebar_btn, "sidebar", "muted")
        _tooltip(self.sidebar_btn, "Hide or show the sidebar (Ctrl+\\)")
        self.sidebar_btn.pack(side="left", padx=(0, 6))
        self.feed_title = ttk.Label(title_row, text=START_TITLE, style="Title.TLabel")
        self.feed_title.pack(side="left")
        self.feed_link = ttk.Label(title_row, text="", style="Link.TLabel", cursor="hand2")
        self.feed_link.pack(side="left", padx=10)
        self.feed_link.bind("<Button-1>", lambda _e: self.feed and webbrowser.open(self.feed.url))

        bar = ttk.Frame(top)
        bar.pack(fill="x", pady=8)
        self.filter_var = tk.StringVar()
        filt = ttk.Entry(bar, textvariable=self.filter_var)
        _placeholder(filt, self.filter_var, FILTER_HINT)
        self.filter_var.trace_add("write", lambda *_: self._refresh_table())
        self.filters_btn = ttk.Button(bar, text=" Filters ▾", style="Toolbutton", command=self._toggle_filters)
        self.icons.bind(self.filters_btn, "filter", "muted")
        self.view_var = tk.StringVar(value=self.settings.get("note_view", "cards"))
        switch = ttk.Frame(bar, padding=3, style="Segment.TFrame")
        switch.pack(side="right", padx=(6, 0))
        for value, label in (("cards", "Cards"), ("table", "Table")):
            b = ttk.Radiobutton(switch, text=" " + label, value=value, variable=self.view_var,
                                style="Segment.Toolbutton", command=lambda: self._set_view(self.view_var.get()))
            self.icons.bind(b, value, "muted", disabled=None, selected="text")
            b.pack(side="left")
        self.filters_btn.pack(side="right", padx=(4, 0))
        # Reload feed: load the open page or database again from Notion (also View menu, Ctrl+R).
        self.reload_btn = ttk.Button(bar, style="Toolbutton", command=self.reload_feed)
        self.icons.bind(self.reload_btn, "refresh", "muted")
        _tooltip(self.reload_btn, "Reload feed: load this page or database again from Notion (Ctrl+R)")
        self.reload_btn.pack(side="right", padx=(4, 0))
        self.reload_btn.state(["disabled"])
        filt.pack(side="left", fill="x", expand=True)

        counts = ttk.Frame(top)
        counts.pack(fill="x")
        self.tick_buttons = [
            ttk.Button(counts, text="Tick shown", command=lambda: self._set_ticks(self.shown, True)),
            ttk.Button(counts, text="Untick all",
                       command=lambda: self._set_ticks(self.feed.entries if self.feed else [], False))]
        for b in self.tick_buttons:  # in both views: ticked notes are what Export can export
            b.pack(side="left", padx=(0, 4))
        self.count_label = ttk.Label(counts, text="", style="Muted.TLabel")
        self.count_label.pack(side="right")

        self.filter_panel = FilterPanel(top, on_change=self._on_filters_changed)
        self.filter_panel.add_btn.state(["disabled"])
        self.filters_visible = False

        self.list_area = ttk.Frame(top)
        self.list_area.pack(fill="both", expand=True, pady=(4, 0))
        self.cards = CardList(self.list_area, on_select=self._on_card_select,
                              on_double=lambda _i: self.edit_note(), on_menu=self._cards_menu,
                              on_tick=self._toggle, is_ticked=lambda iid: iid in self.checked)
        table_frame = ttk.Frame(self.list_area)
        self.table_frame = table_frame
        self.table = ttk.Treeview(table_frame, show="headings", selectmode="browse")
        ys = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        xs = ttk.Scrollbar(table_frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        self.table.bind("<<TreeviewSelect>>", self._on_select)
        self.table.bind("<Button-1>", self._on_table_click, add="+")
        self.table.bind("<space>", lambda _e: self._toggle_selected())
        self.table.bind("<Double-1>", self._on_table_double)
        self.table.bind("<Button-3>", self._table_menu)
        self.table.bind("<Control-c>", lambda _e: self._copy_rows())
        self.table.bind("<Control-C>", lambda _e: self._copy_rows())

        # The open note: read it, or edit it in place.
        self.note_area = ttk.Frame(split, style="Surface.TFrame")
        self.reader = ttk.Frame(self.note_area, style="Surface.TFrame")
        self.reader.pack(fill="both", expand=True)
        rbar = ttk.Frame(self.reader, padding=(20, 8, 12, 8), style="Bar.TFrame")
        rbar.pack(fill="x")
        ttk.Separator(self.reader, orient="horizontal").pack(fill="x")
        self.access_label = ttk.Label(rbar, text="", style="Surface.TLabel")
        self.access_label.pack(side="left")
        self.btn_export = ttk.Button(rbar, text=" Export…", command=self.export)
        self.icons.bind(self.btn_export, "export")
        self.btn_export.pack(side="right")
        open_btn = ttk.Button(rbar, text=" Open in Notion",
                              command=lambda: (self._current_entry() and self._current_entry().url
                                               and webbrowser.open(self._current_entry().url)))
        self.icons.bind(open_btn, "external")
        open_btn.pack(side="right", padx=6)
        self.edit_btn = ttk.Button(rbar, text=" Edit", style="Accent.TButton", command=self.edit_note)
        self.icons.bind(self.edit_btn, "edit", "accent_text")
        self.edit_btn.pack(side="right")
        self.edit_btn.state(["disabled"])
        body = ttk.Frame(self.reader, style="Surface.TFrame")
        body.pack(fill="both", expand=True)
        self.preview = tk.Text(body, relief="flat", borderwidth=0, highlightthickness=0, width=40, padx=26, pady=14)
        psb = ttk.Scrollbar(body, orient="vertical", command=self.preview.yview)
        self.preview.configure(yscrollcommand=theming.autohide(psb))
        self.preview.pack(side="left", fill="both", expand=True)
        self.renderer = PreviewRenderer(self.preview)
        self.image_loader = TkImageLoader(self.runner, lambda: self.source)
        self.renderer.image_loader = self.image_loader
        self.renderer.on_image_ready = self._image_arrived
        self.renderer.set_base_size(self.prefs.preview_font_size)
        self.renderer.clear(START_HINT)
        self.editor = NoteEditorPanel(self.note_area, on_save=self._save_note, on_cancel=self._leave_editor,
                                      font_size=self.prefs.preview_font_size + 1, icons=self.icons,
                                      image_loader=self.image_loader)

        split.add(top, weight=2)
        split.add(self.note_area, weight=3)
        self._set_view(self.view_var.get())
        return split

    def _set_view(self, view: str) -> None:
        cards = view != "table"
        self.view_var.set("cards" if cards else "table")
        (self.table_frame if cards else self.cards).pack_forget()
        (self.cards if cards else self.table_frame).pack(fill="both", expand=True)
        self.settings.set("note_view", "cards" if cards else "table")

    def _on_card_select(self, item_id: str) -> None:
        if self.editing:  # one note at a time: keep the note being edited selected
            self.cards.select(self.editor.entry.id if self.editor.entry else None)
            return
        if self.table.exists(item_id) and self.table.selection() != (item_id,):
            self.table.selection_set(item_id)
            self.table.see(item_id)

    def _refresh_cards(self) -> None:
        feed = self.feed
        items = []
        for e in self.shown if feed else []:
            title, snippet, date, status = card_parts(feed, e)
            items.append((e.id, title, snippet, card_labels(feed, e, date, status)))
        self.cards.set_items(items)
        sel = self.table.selection()
        self.cards.select(sel[0] if sel else None)

    def _build_statusbar(self) -> None:
        bar = ttk.Frame(self.root, padding=(8, 2))
        bar.pack(side="bottom", fill="x", before=self.root.pack_slaves()[0])
        self.status = ttk.Label(bar, text="")
        self.status.pack(side="left")
        self.user_label = ttk.Label(bar, text="Not signed in", style="Muted.TLabel")
        self.user_label.pack(side="right")
        self._status_job: Optional[str] = None

    def show_status(self, text: str, timeout_ms: int = 0) -> None:
        self.status.configure(text=text)
        if self._status_job:
            self.root.after_cancel(self._status_job)
            self._status_job = None
        if timeout_ms:
            self._status_job = self.root.after(timeout_ms, lambda: self.status.configure(text=""))

    # --------------------------------------------------------------- session
    def start(self) -> None:
        self.root.after(3000, self.updater.auto_check)  # after sign-in has started; it runs in the background
        if not self.settings.get("guide_shown"):
            # First run: the guide is the welcome screen, then sign in.
            self.settings.set("guide_shown", True)
            self.open_guide(first_run=True)
        creds = auth.load() if self.prefs.auto_sign_in else None
        if creds:
            self._connect(creds)
        else:
            self.sign_in()

    def open_guide(self, first_run: bool = False, master: Optional[tk.Misc] = None) -> GuideWindow:
        """Help > Getting started guide (F1). On first run it is modal, before sign-in."""
        window = GuideWindow(master or self.root, first_run=first_run, font_size=self.prefs.preview_font_size)
        if first_run:
            window.show()
        return window

    def sign_in(self) -> None:
        """Open the sign-in window (also used to switch account)."""
        dialog = LoginDialog(self.root, self.runner, self.prefs.login_method, self.prefs.remember_sign_in,
                             open_guide=lambda master: self.open_guide(master=master))
        creds = dialog.show()
        if not creds:
            return
        if dialog.remember_me != self.prefs.remember_sign_in:  # the choice made here becomes the setting
            self.prefs.remember_sign_in = dialog.remember_me
            self.settings.set("remember_sign_in", dialog.remember_me)
        if dialog.remember_me:
            if not auth.save(creds):
                self.show_status("Could not store credentials in the credential manager.", 8000)
        else:
            auth.clear()
        if self.creds:
            self._reset_view()  # switching account: drop what the previous account loaded
        self._activate(creds, dialog.display_name)

    def _connect(self, creds: auth.Credentials) -> None:
        self.show_status("Connecting to Notion…")
        source = auth.make_source(creds)

        def ok(name: str) -> None:
            self._activate(creds, name, source)

        def fail(exc: Exception) -> None:
            self.show_status("")
            if isinstance(exc, NetworkError) and self._start_offline(creds):
                return
            if isinstance(exc, AuthError):
                auth.clear()
                messagebox.showinfo("Sign in again", str(exc), parent=self.root)
                self.sign_in()
            else:
                messagebox.showwarning("Could not reach Notion", str(exc), parent=self.root)

        self.runner.run(source.whoami, on_done=ok, on_failed=fail, lock=None)

    def _activate(self, creds: auth.Credentials, name: str, source=None, reopen: bool = True,
                  offline: bool = False) -> None:
        self.creds = creds
        self.account_name = name
        # Every call goes through the offline library: saved as it loads, answered from it when offline.
        self.source = CachedSource(source or auth.make_source(creds), self.offline_store, name,
                                   save=self.prefs.offline_enabled, offline=offline)
        self._show_connection()
        self._set_signed_in(True)
        self.show_status("Signed in.", 4000)
        self._load_notion_photo()
        self.refresh_workspaces()
        last = self.settings.get("last_source", "")
        if reopen and self.prefs.reopen_last_feed and last and not self.feed:
            self.url_var.set(last)
            self.load_from_url()

    def _load_notion_photo(self) -> None:
        """Fetch your Notion profile photo in the background; initials show until (or unless) it arrives."""
        self.notion_photo = None
        source = self.source
        if not source or self.offline or not hasattr(source, "profile_photo"):
            return

        def ok(data) -> None:
            if self.source is source:
                self.notion_photo = data
                self._show_account(*getattr(self, "_account_shown", ("", "")))

        self.runner.run(avatar.fetch_notion_photo, source, on_done=ok, on_failed=lambda _exc: None)

    def _start_offline(self, creds: auth.Credentials) -> bool:
        """No connection at start-up: open the saved copies of the last account, if there are any."""
        name = self.offline_store.get_meta("last_account")
        if not name or self.offline_store.workspaces(name) is None:
            return False
        self._activate(creds, name, offline=True)
        self.show_status("No connection to Notion: showing the copies saved on this computer. "
                         "Press F5 to try again.", 15000)
        return True

    @property
    def offline(self) -> bool:
        return bool(getattr(self.source, "offline", False))

    def _show_connection(self) -> None:
        if not self.creds:
            return
        mode = "session" if self.creds.mode == auth.MODE_SESSION else "integration"
        text = f"Signed in as {self.account_name} ({mode})"
        self.user_label.configure(text=text + ("  ·  ⚠ Offline: saved copies" if self.offline else ""))
        self._show_account(self.account_name, "Offline: saved copies" if self.offline else
                           ("Signed in" if mode == "session" else "Integration"))

    def _show_account(self, account: str, detail: str) -> None:
        """The sidebar's account header: initials in a circle, name, email address and how you are connected."""
        th = theming.current()
        name, email = auth.split_account(account)
        words = [w for w in name.replace("@", " ").replace(".", " ").split() if w[:1].isalnum()]
        initials = "".join(w[0] for w in words[:2]).upper()
        c = self.avatar
        c.delete("all")
        c.configure(background=th.side_bg)
        photo = avatar.picture(self.prefs.avatar, self.prefs.avatar_file, self.notion_photo) if name else None
        self._avatar_image = _round_photo(self.root, photo, int(c.cget("width"))) if photo else None
        if self._avatar_image is not None:
            c.create_image(16, 16, image=self._avatar_image)
        elif initials:
            c.create_oval(1, 1, 31, 31, fill=th.accent, outline="")
            c.create_text(16, 16, text=initials, fill=th.accent_text, font=(theming.ui_family(), 9, "bold"))
        self.side_name.configure(text=name or "Not signed in")
        self.side_email.configure(text=_shorten(email, self.side_email, 220))
        if email:
            self.side_email.pack(anchor="w", before=self.side_detail)
        else:
            self.side_email.pack_forget()
        self.side_detail.configure(text=detail)
        self._account_shown = (account, detail)

    def sign_out(self) -> None:
        also = (" and clear the Notion login in the sign-in window"
                if self.prefs.clear_browser_on_sign_out else "")
        if not messagebox.askyesno("Sign out", f"Sign out, forget the saved sign-in{also}?", parent=self.root):
            return
        auth.clear()
        if self.prefs.clear_browser_on_sign_out:
            clear_browser_session()
        self._reset_view()
        self.source = self.creds = None
        self.account_name = ""
        self.notion_photo = None
        self.user_label.configure(text="Not signed in")
        self._show_account("", "")
        self._set_signed_in(False)

    def _reset_view(self) -> None:
        """Forget everything loaded through the current account."""
        self.feed = None
        self._clear_feed()
        self.page_previews.clear()
        self.ws_tree.delete(*self.ws_tree.get_children())
        self.guest_tree.delete(*self.guest_tree.get_children())
        self.workspace_nodes = {}
        if self.changelog_task:
            self.changelog_task.cancel()
            self.changelog_task = None
        if self.offline_task:
            self.offline_task.cancel()
            self.offline_task = None

    def _clear_feed(self) -> None:
        """Back to the empty start page: no feed, no table, no preview, no filters."""
        if self.editing:
            self._leave_editor(force=True)
        self.feed_permission = None
        self._permission_feed_id = None
        self.feed = None
        self.checked.clear()
        self.loading_bodies.clear()
        self.hover.hide()
        self._set_columns([])
        self.filter_panel.set_feed(None, [])
        if self.filters_visible:
            self._toggle_filters()
        if _real_text(self.url_var):
            self.url_var.set("")
        self.feed_title.configure(text=START_TITLE)
        self.feed_link.configure(text="")
        self.renderer.clear(START_HINT)
        self.count_label.configure(text="")

    def housekeeping(self) -> None:
        """Before closing: clear the feed on screen. The next start opens on the empty start page,
        unless "Reopen what I was viewing last time" is ticked."""
        if self.prefs.reopen_last_feed and self.feed and self.feed.url:
            self.settings.set("last_source", self.feed.url)
        elif not self.prefs.reopen_last_feed:
            self.settings.remove("last_source")  # also left behind by versions that always reopened it
        self._clear_feed()

    def _set_signed_in(self, on: bool) -> None:
        state_on, state_off = (["!disabled"], ["disabled"])
        self.btn_export.state(state_on if on else state_off)
        self.refresh_btn.state(state_on if on else state_off)
        self.guest_refresh_btn.state(state_on if on else state_off)
        self.reload_btn.state(state_on if on else state_off)
        self.file_menu.entryconfigure(0, state="disabled" if on else "normal")
        self.file_menu.entryconfigure(1, state="normal" if on else "disabled")

    def _on_error(self, what: str):
        def handler(exc: Exception) -> None:
            self.show_status("")
            if isinstance(exc, AuthError):
                messagebox.showinfo("Session expired", str(exc), parent=self.root)
                auth.clear()
                self._set_signed_in(False)
                self.sign_in()
                return
            details = getattr(exc, "traceback_text", "")
            if details:
                print(details, file=sys.stderr)
            messagebox.showwarning(what, str(exc), parent=self.root)
        return handler

    # ------------------------------------------------------------- workspaces
    def refresh_workspaces(self) -> None:
        if not self.source:
            return
        if self.offline:
            self.source.go_online()  # Refresh is also "try to reconnect"
        self.hover.hide()
        self.page_previews.clear()
        self.tree_nodes.clear()
        self.node_tree.clear()
        for tree in (self.guest_tree, self.ws_tree):
            tree.delete(*tree.get_children())
            tree.insert("", "end", text="Loading…")

        def ok(nodes: list[TreeNode]) -> None:
            self.workspace_nodes = {n.id: n for n in nodes if n.kind == "workspace"}
            self._update_recent_workspaces()
            guests = [n for n in nodes if n.is_guest]
            members = [n for n in nodes if not n.is_guest]

            # Guest workspaces: opened straight away to show what was shared with you.
            self.guest_tree.delete(*self.guest_tree.get_children())
            for node in guests:
                iid = self._tree_insert(self.guest_tree, "", node)
                self.guest_tree.item(iid, open=True)
                self._load_tree_children(iid)
            if not guests:
                self.guest_tree.insert("", "end", text="You are not a guest in any workspace.")

            self.ws_tree.delete(*self.ws_tree.get_children())
            for node in members:
                self._tree_insert(self.ws_tree, "", node)
            if len(members) == 1:
                first = self.ws_tree.get_children()[0]
                self.ws_tree.item(first, open=True)
                self._load_tree_children(first)
            if not members:
                self.ws_tree.insert("", "end", text="None of your own — see Guest workspaces." if guests
                                    else "No workspaces — paste a page link above.")
            self._show_connection()
            if self.offline:
                self.show_status("Offline: showing the workspaces saved on this computer. Press F5 to try again.",
                                 10000)
            self._record_changes(list(self.workspace_nodes.values()))

        def fail(exc: Exception) -> None:
            for tree in (self.guest_tree, self.ws_tree):
                tree.delete(*tree.get_children())
                tree.insert("", "end", text="Could not list workspaces — paste a page link above.")
            self._on_error("Could not list workspaces")(exc)

        self.runner.run(self.source.list_workspaces, on_done=ok, on_failed=fail)

    def _tree_insert(self, tree: ttk.Treeview, parent: str, node: TreeNode) -> str:
        iid = f"n{next(self._iid)}"
        label = f"{node.icon}  {node.title}" if node.icon else f" {node.title}"
        if node.is_guest:
            label += "  (guest)"
        tree.insert(parent, "end", iid=iid, text=label)
        if not node.icon:
            self._set_tree_icon(tree, iid, NODE_ICONS.get(node.kind, "page"))
        self.tree_nodes[iid] = node
        self.node_tree[iid] = tree
        if node.has_children:
            tree.insert(iid, "end", iid=f"{iid}:placeholder", text="Loading…")
        return iid

    def _on_tree_open(self, event=None) -> None:
        tree = event.widget if event is not None else self.ws_tree
        self._load_tree_children(tree.focus())

    def _load_tree_children(self, iid: str) -> None:
        tree = self.node_tree.get(iid)
        placeholder = f"{iid}:placeholder"
        if not tree or not tree.exists(placeholder) or tree.item(placeholder, "text") != "Loading…":
            return
        tree.item(placeholder, text="Loading…  ")  # mark as in progress
        node = self.tree_nodes[iid]

        def ok(children: list[TreeNode]) -> None:
            if not tree.exists(iid):
                return
            tree.delete(*tree.get_children(iid))
            for child in children:
                self._tree_insert(tree, iid, child)
            if not children:
                tree.insert(iid, "end", text="(no sub-pages)")

        def fail(exc: Exception) -> None:
            if tree.exists(iid):
                tree.delete(*tree.get_children(iid))
                tree.insert(iid, "end", text=f"(could not load: {exc})")

        self.runner.run(self.source.list_children, node, on_done=ok, on_failed=fail)

    def _on_tree_activate(self, event=None):
        tree = event.widget if event is not None else self.ws_tree
        node = self.tree_nodes.get(tree.focus())
        if node and node.kind in ("page", "database"):
            self.load_feed(node.id)
            return "break"
        return None

    def _tree_menu(self, event) -> None:
        tree = event.widget
        iid = tree.identify_row(event.y)
        node = self.tree_nodes.get(iid)
        if self.refresh_btn.instate(["disabled"]):  # not signed in
            return
        menu = tk.Menu(self.root, tearoff=False)
        if node:
            tree.selection_set(iid)
            tree.focus(iid)
            if node.kind in ("page", "database"):
                menu.add_command(label="Load into the table", command=lambda: self.load_feed(node.id))
                menu.add_command(label="Open in Notion", command=lambda: webbrowser.open(page_url(node.id)))
                menu.add_command(label="Copy title", command=lambda: self._copy(node.title, "Title"))
                menu.add_command(label="Copy link", command=lambda: self._copy(page_url(node.id)))
                menu.add_separator()
            if node.has_children:
                menu.add_command(label=feed_view.refresh_label(node), command=lambda: self.refresh_tree_item(iid))
        menu.add_command(label="Refresh workspaces", accelerator="F5", command=self.refresh_workspaces)
        theming.style_menu(menu).tk_popup(event.x_root, event.y_root)

    def refresh_tree_item(self, iid: str) -> None:
        """Load one workspace, teamspace or page's contents again, without reloading every workspace."""
        tree, node = self.node_tree.get(iid), self.tree_nodes.get(iid)
        if not tree or not node or not node.has_children or not self.source or not tree.exists(iid):
            return
        self.hover.hide()
        self.page_previews.clear()
        self._forget_tree_children(tree, iid)
        tree.insert(iid, "end", iid=f"{iid}:placeholder", text="Loading…")
        tree.item(iid, open=True)
        self._load_tree_children(iid)
        self.show_status(f"Refreshing {node.title}…", 3000)

    def _forget_tree_children(self, tree: ttk.Treeview, iid: str) -> None:
        for child in tree.get_children(iid):
            self._forget_tree_children(tree, child)
            self.tree_nodes.pop(child, None)
            self.node_tree.pop(child, None)
        tree.delete(*tree.get_children(iid))

    def _copy(self, text: str, what: str = "Link") -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.show_status(f"{what} copied.", 3000)

    # ------------------------------------------------------------- table menu
    def _row_text(self, entry: Entry) -> str:
        """A table row as tab-separated text (pastes into Excel as cells)."""
        md = self.markdown_var.get()
        cols = feed_view.columns(self.feed)
        return "\t".join(feed_view.cell_display(self.feed, entry, c, md) for c in range(len(cols)))

    def _copy_rows(self, entries: Optional[list[Entry]] = None) -> str:
        entries = entries if entries is not None else [e for e in map(self._entry, self.table.selection()) if e]
        if not entries or not self.feed:
            return "break"
        header = "\t".join(feed_view.columns(self.feed))
        rows = [self._row_text(e) for e in entries]
        self._copy("\n".join([header] + rows) if len(rows) > 1 else rows[0],
                   "Row" if len(rows) == 1 else f"{len(rows)} rows")
        return "break"

    def _table_menu(self, event) -> str:
        iid = self.table.identify_row(event.y)
        entry = self._entry(iid) if iid else None
        menu = tk.Menu(self.root, tearoff=False)
        if entry:
            self.table.selection_set(iid)
            self.table.focus(iid)
            menu.add_command(label="Copy title", command=lambda: self._copy(entry.title, "Title"))
            menu.add_command(label="Copy row", accelerator="Ctrl+C", command=lambda: self._copy_rows([entry]))
            menu.add_command(label="Copy link", command=lambda: self._copy(entry.url),
                             state="normal" if entry.url else "disabled")
            menu.add_command(label="Open in Notion", command=lambda: webbrowser.open(entry.url),
                             state="normal" if entry.url else "disabled")
            menu.add_separator()
            menu.add_command(label="Untick" if entry.id in self.checked else "Tick",
                             command=lambda: self._toggle(entry.id))
            menu.add_separator()
            can_edit = bool(self.feed_permission and self.feed_permission.can_write and not self.offline
                            and not self.editing)
            menu.add_command(label="Edit note", accelerator="F2", command=self.edit_note,
                             state="normal" if can_edit else "disabled")
            self._add_manage_items(menu, entry)
        if self.shown:
            menu.add_command(label="Tick all shown", command=lambda: self._set_ticks(self.shown, True))
            menu.add_command(label="Untick all", command=lambda: self._set_ticks(self.feed.entries, False))
            menu.add_command(label="Copy all shown rows", command=lambda: self._copy_rows(list(self.shown)))
        if menu.index("end") is not None:
            theming.style_menu(menu).tk_popup(event.x_root, event.y_root)
        return "break"

    # ------------------------------------------------------------------ feeds
    def load_from_url(self) -> None:
        target = extract_id(_real_text(self.url_var))
        if not target:
            messagebox.showinfo("Not a Notion link",
                                "Paste a link to a Notion page or database (or its 32-character id).",
                                parent=self.root)
            return
        self.load_feed(target)

    def reload_feed(self) -> None:
        if self.feed and self.source:
            self.load_feed(self.feed.id)

    def load_feed(self, target_id: str) -> None:
        if not self.source:
            self.sign_in()
            return
        self.show_status("Loading…")
        previous = self.feed_title.cget("text")
        self.feed_title.configure(text="Loading…")

        def ok(feed: Feed) -> None:
            self.feed = feed
            self.checked.clear()
            self.loading_bodies.clear()
            self.sort_column = feed_view.default_sort_column(feed)
            self.sort_desc = True
            self._set_columns(feed_view.columns(feed))
            saved = (self.settings.get("filters", {}) or {}).get(feed.id, [])
            self.filter_panel.set_feed(feed, filters_from_json(feed, saved))  # also refreshes the table
            if self.filter_panel.rows and not self.filters_visible:
                self._toggle_filters()
            self.feed_title.configure(text=feed.title + (f"  (saved copy, {_saved_when(feed.saved_at)})"
                                                         if feed.saved_at else ""))
            self.feed_link.configure(text="open in Notion")
            self.renderer.clear("Select a note to preview it.")
            self._record_feed(feed)
            self._show_connection()
            if feed.saved_at:
                self.show_status(f"Offline: showing the copy of {len(feed.entries)} note(s) saved on "
                                 f"{_saved_when(feed.saved_at)}.", 10000)
            else:
                self.show_status(f"Loaded {len(feed.entries)} note(s).", 5000)
                if self.prefs.offline_enabled and self.prefs.offline_contents:
                    self.save_for_offline(quiet=True)
            self._remember_recent(feed)
            self._check_permission(feed)
            if self.manage_window is not None and self.manage_window.winfo_exists():
                if feed.kind == "database":
                    self.manage_window.set_feed(feed)
                else:
                    self.manage_window.destroy()
            target = self.select_after_load.replace("-", "")
            self.select_after_load = ""
            rows = self.table.get_children()
            chosen = next((r for r in rows if target and r.replace("-", "") == target), rows[0] if rows else None)
            if chosen:
                self.table.selection_set(chosen)
                self.table.focus(chosen)
                self.table.see(chosen)

        def fail(exc: Exception) -> None:
            self.feed_title.configure(text=previous)
            self._on_error("Could not load")(exc)

        self.runner.run(self.source.load_feed, target_id, on_done=ok, on_failed=fail)

    def _set_columns(self, names: list[str]) -> None:
        self.table.delete(*self.table.get_children())
        ids = ["tick"] + [f"c{i}" for i in range(len(names))]
        self.table.configure(columns=ids, displaycolumns=ids if names else ())
        if not names:
            return
        self.table.heading("tick", text=TICK_ON, command=lambda: self._set_ticks(self.shown, True))
        self.table.column("tick", width=34, minwidth=34, stretch=False, anchor="center")
        for i, name in enumerate(names):
            self.table.heading(f"c{i}", text=name, anchor="w", command=lambda c=i: self._sort_by(c))
            md = self.markdown_var.get()
            texts = [feed_view.cell_display(self.feed, e, i, md) for e in self.feed.entries[:200]] if self.feed else []
            longest = max([len(name)] + [len(t) for t in texts])
            self.table.column(f"c{i}", width=min(360, max(70, longest * 7 + 16)),
                              stretch=i == len(names) - 1, anchor="w")

    def _sort_by(self, column: int) -> None:
        if column == self.sort_column:
            self.sort_desc = not self.sort_desc
        else:
            self.sort_column, self.sort_desc = column, False
        self._refresh_table()

    def _refresh_table(self) -> None:
        if not self.feed:
            return
        feed = self.feed
        selected = self.table.selection()
        query = _real_text(self.filter_var)
        filters = self.filter_panel.filters()
        md = self.markdown_var.get()
        self.shown = sorted((e for e in feed.entries if feed_view.passes(feed, e, query, filters)),
                            key=lambda e: feed_view.sort_key(feed, e, self.sort_column, md), reverse=self.sort_desc)
        self.table.delete(*self.table.get_children())
        cols = feed_view.columns(feed)
        for row, e in enumerate(self.shown):
            values = [TICK_ON if e.id in self.checked else TICK_OFF]
            values += [feed_view.cell_display(feed, e, c, md) for c in range(len(cols))]
            self.table.insert("", "end", iid=e.id, values=values, tags=("odd",) if row % 2 else ())
        for i, name in enumerate(cols):
            arrow = (" ▼" if self.sort_desc else " ▲") if i == self.sort_column else ""
            self.table.heading(f"c{i}", text=name + arrow)
        keep = [s for s in selected if self.table.exists(s)]
        if keep:
            self.table.selection_set(keep)
            self.table.see(keep[0])
        self._update_counts()
        self._refresh_cards()

    def _update_counts(self) -> None:
        total = len(self.feed.entries) if self.feed else 0
        self.count_label.configure(text=f"{len(self.shown)} of {total} shown · {len(self.checked)} ticked")

    def _toggle_filters(self) -> None:
        self.filters_visible = not self.filters_visible
        if self.filters_visible:
            self.filter_panel.pack(fill="x", pady=(0, 6), before=self.list_area)
            if self.feed and not self.filter_panel.rows:
                self.filter_panel.add_filter()
        else:
            self.filter_panel.pack_forget()
        self._update_filters_button()

    def _update_filters_button(self) -> None:
        active = self.filter_panel.active_count()
        arrow = "▴" if self.filters_visible else "▾"
        self.filters_btn.configure(text=f" Filters ({active}) {arrow}" if active else f" Filters {arrow}")

    def _on_filters_changed(self) -> None:
        if not hasattr(self, "table"):
            return  # still building the window
        if self.feed:
            saved = dict(self.settings.get("filters", {}) or {})
            saved[self.feed.id] = filters_to_json(self.filter_panel.filters())
            self.settings.set("filters", saved)
        self._update_filters_button()
        self._refresh_table()

    def _entry(self, iid: str) -> Optional[Entry]:
        if not self.feed:
            return None
        return next((e for e in self.feed.entries if e.id == iid), None)

    def _set_ticks(self, entries: list[Entry], on: bool) -> None:
        for e in entries:
            (self.checked.add if on else self.checked.discard)(e.id)
            if self.table.exists(e.id):
                self.table.set(e.id, "tick", TICK_ON if on else TICK_OFF)
        self.cards.redraw()
        self._update_counts()

    def _toggle(self, iid: str) -> None:
        entry = self._entry(iid)
        if entry:
            self._set_ticks([entry], entry.id not in self.checked)

    def _toggle_selected(self):
        for iid in self.table.selection():
            self._toggle(iid)
        return "break"

    def _on_table_click(self, event) -> None:
        if self.table.identify_region(event.x, event.y) == "cell" and self.table.identify_column(event.x) == "#1":
            self._toggle(self.table.identify_row(event.y))

    def _on_table_double(self, event) -> None:
        if self.table.identify_region(event.x, event.y) != "cell" or self.table.identify_column(event.x) == "#1":
            return
        entry = self._entry(self.table.identify_row(event.y))
        if entry and entry.url:
            webbrowser.open(entry.url)

    def _current_entry(self) -> Optional[Entry]:
        sel = self.table.selection()
        return self._entry(sel[0]) if sel else None

    def _on_select(self, _event=None) -> None:
        entry = self._current_entry()
        if self.editing and self.editor.entry and entry is not self.editor.entry and                 self.table.exists(self.editor.entry.id):
            self.table.selection_set(self.editor.entry.id)  # keep the note being edited selected
            return
        self.cards.select(entry.id if entry else None)
        self._update_note_buttons()
        if not entry:
            return
        self._show_entry(entry)
        self._ensure_body(entry)

    def _ensure_body(self, entry: Entry) -> None:
        """Load the page content in the background, then refresh the preview and hover popup."""
        if entry.body_loaded or id(entry) in self.loading_bodies or not self.source:
            return
        self.loading_bodies.add(id(entry))

        def ok(blocks, e=entry) -> None:
            e.blocks = blocks
            self.loading_bodies.discard(id(e))
            if self._current_entry() is e:
                self._show_entry(e)
                if self.edit_when_loaded == e.id:
                    self.edit_when_loaded = ""
                    self.show_status("")
                    self.edit_note()
            if self.copy_when_loaded == e.id:
                self.copy_when_loaded = ""
                self.show_status("")
                self.duplicate_note(e)
            self.hover.refresh(("entry", e.id))

        def fail(exc: Exception, e=entry) -> None:
            self.loading_bodies.discard(id(e))
            if isinstance(exc, AuthError):
                self._on_error("Could not load page")(exc)
            elif self._current_entry() is e:
                self.renderer.clear(f"Could not load this page: {exc}")

        self.runner.run(self.source.load_body, entry, on_done=ok, on_failed=fail)

    def _image_arrived(self) -> None:
        """A picture in the open note has downloaded: redraw the note (once for several), keeping the place."""
        if getattr(self, "_image_job", None):
            return

        def redraw() -> None:
            self._image_job = None
            entry = self._current_entry()
            if entry is not None and not self.editing:
                top = self.preview.yview()[0]
                self._show_entry(entry)
                self.preview.yview_moveto(top)
        self._image_job = self.root.after(150, redraw)

    def _show_entry(self, entry: Entry) -> None:
        shown = display_entry(entry, self.markdown_var.get())
        self.renderer.render(shown, self.feed.property_names if self.feed else None, self.markdown_var.get())

    # ----------------------------------------------------------------- hover
    def _table_hover_key(self, event):
        if self.table.identify_region(event.x, event.y) != "cell":
            return None
        iid = self.table.identify_row(event.y)
        return ("entry", iid) if iid and self._entry(iid) else None

    def _tree_hover_key(self, event):
        iid = event.widget.identify_row(event.y)  # Workspaces or Guest workspaces tree
        return ("node", iid) if iid in self.tree_nodes else None

    def _hover_content(self, key):
        kind, ident = key
        md = self.markdown_var.get()
        if kind == "entry":
            entry = self._entry(ident)
            if not entry:
                return None
            self._ensure_body(entry)
            return display_entry(entry, md, HOVER_MAX_BLOCKS), self.feed.property_names if self.feed else None

        node = self.tree_nodes.get(ident)
        if not node:
            return None
        icon = node.icon or NODE_EMOJI.get(node.kind, "")
        if node.kind in ("workspace", "teamspace"):
            what = ("Guest workspace: you can see the pages shared with you."
                    if node.is_guest else node.kind.capitalize())
            return Entry(id=node.id, title=f"{icon} {node.title}", blocks=[_note(what), _note("Expand it to browse.")]), None
        if node.kind == "database":
            return Entry(id=node.id, title=f"{icon} {node.title}", url=page_url(node.id), blocks=[
                _note("Database. Double-click to load it into the table.")]), None
        if node.id not in self.page_previews:
            self._load_page_preview(node, key)
        page = Entry(id=node.id, title=node.title, url=page_url(node.id), blocks=self.page_previews.get(node.id))
        return display_entry(page, md, HOVER_MAX_BLOCKS), None

    def _load_page_preview(self, node: TreeNode, key) -> None:
        if not self.source or node.id in self.loading_bodies:
            return
        self.loading_bodies.add(node.id)

        def ok(blocks) -> None:
            self.loading_bodies.discard(node.id)
            self.page_previews[node.id] = blocks
            self.hover.refresh(key)

        def fail(exc: Exception) -> None:
            self.loading_bodies.discard(node.id)
            self.page_previews[node.id] = [_note(f"Could not load this page: {exc}")]
            self.hover.refresh(key)

        self.runner.run(self.source.load_body, Entry(id=node.id, title=node.title, url=page_url(node.id)),
                        on_done=ok, on_failed=fail)

    def _on_markdown_toggled(self) -> None:
        self.settings.set("interpret_markdown", self.markdown_var.get())
        self.prefs.interpret_markdown = self.markdown_var.get()
        self.hover.popup.interpret_markdown = self.markdown_var.get()
        self._refresh_table()
        entry = self._current_entry()
        if entry:
            self._show_entry(entry)

    def _on_hover_toggled(self) -> None:
        self.settings.set("hover_preview", self.hover_var.get())
        self.prefs.hover_preview = self.hover_var.get()
        self.hover.enabled = self.hover_var.get()
        if not self.hover.enabled:
            self.hover.hide()

    # ----------------------------------------------------------------- export
    def export(self) -> None:
        if not self.feed or not self.feed.entries:
            messagebox.showinfo("Nothing to export", "Load a page or database first.", parent=self.root)
            return
        visible = list(self.shown)
        shown_ids = {e.id for e in visible}
        checked = [e for e in visible if e.id in self.checked]
        checked += [e for e in self.feed.entries if e.id in self.checked and e.id not in shown_ids]

        opts = ExportDialog(self.root, len(checked), len(visible), self.export_options).show()
        if not opts:
            return
        self.export_options = opts
        self.settings.set("export_options", asdict(opts))
        self.prefs.export_options = opts
        entries = checked if opts.checked_only else visible
        if not entries:
            messagebox.showinfo("Nothing to export", "No notes match the selection.", parent=self.root)
            return

        ext = FORMATS[opts.fmt]
        start_dir = self.settings.get("export_dir") or str(Path.home() / "Documents")
        if opts.per_entry:
            folder = filedialog.askdirectory(parent=self.root, initialdir=start_dir,
                                             title="Choose a folder for the exported files")
            if not folder:
                return
            target = Path(folder) / safe_filename(self.feed.title)
            self.settings.set("export_dir", folder)
        else:
            types = [SAVE_TYPES[opts.fmt]]
            path = filedialog.asksaveasfilename(parent=self.root, initialdir=start_dir, defaultextension=ext,
                                                initialfile=safe_filename(self.feed.title) + ext,
                                                filetypes=types, title="Export notes")
            if not path:
                return
            target = Path(path)
            self.settings.set("export_dir", str(target.parent))

        task = None
        progress = ProgressDialog(self.root, "Exporting", on_cancel=lambda: task and task.cancel())

        def ok(paths) -> None:
            progress.destroy()
            if paths is None:
                self.show_status("Export cancelled.", 5000)
                return
            first = paths[0]
            self.show_status(f"Exported {len(entries)} note(s) to {first}", 10000)
            if messagebox.askyesno("Export complete",
                                   f"Exported {len(entries)} note(s).\n\n{first}\n\nOpen it now?",
                                   parent=self.root):
                _open_path(first)
            current = self._current_entry()
            if current:
                self._show_entry(current)

        def fail(exc: Exception) -> None:
            progress.destroy()
            self._on_error("Export failed")(exc)

        task = self.runner.run(run_export, self.source, self.feed, entries, opts, target,
                               on_done=ok, on_failed=fail, on_progress=progress.update_progress,
                               report_progress=True)

    # --------------------------------------------------------------- settings
    def open_settings(self, tab: str = "") -> SettingsDialog:
        return SettingsDialog(self.root, Preferences.load(self.settings.get), self.apply_preferences,
                              clear_recent=self._clear_recent, clear_filters=self._clear_filters,
                              open_data_folder=lambda: _open_path(log_dir()),
                              account_status=self._account_status, is_signed_in=lambda: self.creds is not None,
                              sign_in=self.sign_in, sign_out=self.sign_out,
                              view_change_logs=self.open_change_logs,
                              offline_info=self._offline_info, clear_offline=self.offline_store.clear,
                              check_updates=lambda: self.updater.check(True), tab=tab,
                              icons=self.icons)

    def _account_status(self) -> list[str]:
        saved = (auth.load() is not None) if self.creds else None
        return auth.describe(self.creds, self.account_name, saved)

    def _save_prefs(self, prefs: Preferences) -> None:
        """Store settings changed outside the Settings window (e.g. when updates were last checked)."""
        prefs.save(self.settings.set)
        self.prefs = prefs

    def apply_preferences(self, prefs: Preferences) -> None:
        """Save the settings and apply them to the running window."""
        prefs.save(self.settings.set)
        self.prefs = prefs
        # Keep me signed in: remove or (re)store the saved sign-in to match.
        if not prefs.remember_sign_in:
            auth.clear()
        elif self.creds and auth.load() is None:
            auth.save(self.creds)
        self.export_options = prefs.export_options
        if isinstance(self.source, CachedSource):
            self.source.save = prefs.offline_enabled
        self.hover.delay_ms = prefs.hover_delay_ms
        self.recent.set_limit(prefs.recent_limit)
        self._save_recent()
        self.renderer.set_base_size(prefs.preview_font_size)
        self.hover.popup.renderer.set_base_size(prefs.preview_font_size)
        if self.hover_var.get() != prefs.hover_preview:
            self.hover_var.set(prefs.hover_preview)
            self._on_hover_toggled()
        if self.markdown_var.get() != prefs.interpret_markdown:
            self.markdown_var.set(prefs.interpret_markdown)
            self._on_markdown_toggled()
        if prefs.theme != self.theme_var.get():
            self.set_theme(prefs.theme)
        entry = self._current_entry()
        if entry:
            self._show_entry(entry)
        if self._change_logs_open():
            self.changelog_window.set_folder(prefs.changelog_folder)
        self._show_account(*getattr(self, "_account_shown", ("", "")))  # the profile picture may have changed
        self.show_status("Settings saved.", 3000)

    # ------------------------------------------------------------- change log
    def _snapshots(self) -> changelog.SnapshotStore:
        return changelog.snapshot_store(log_dir(), self.account_name)

    def _record_changes(self, workspaces: list[TreeNode]) -> None:
        """After a refresh: compare every workspace with the last refresh and write change logs."""
        if not (self.prefs.changelog_enabled and self.source and workspaces) or self.changelog_task \
                or self.offline:  # saved copies cannot tell what changed in Notion
            return
        source = changelog.LockedSource(self.source, SOURCE_LOCK)
        task_box: list[Task] = []

        def current() -> bool:  # ignore results of a check that was cancelled (sign-out, account switch)
            return bool(task_box) and self.changelog_task is task_box[0]

        def ok(paths) -> None:
            if not current():
                return
            self.changelog_task = None
            if paths:
                self.show_status(f"Change log: {len(paths)} log(s) written — View → Change logs (Ctrl+L).", 10000)
                if self._change_logs_open():
                    self.changelog_window.reload()
            else:
                self.show_status("Change log: no changes since the last refresh.", 5000)

        def fail(exc: Exception) -> None:
            if not current():
                return
            self.changelog_task = None
            log_exception(type(exc), exc, exc.__traceback__)
            self.show_status(f"Could not write the change log: {exc}", 10000)

        def progress(_done: int, _total: int, text: str) -> None:
            if text and current():
                self.show_status(text)

        task = self.runner.run(changelog.record, source, workspaces, self._snapshots(), self.prefs.changelog_folder,
                               include_rows=self.prefs.changelog_rows, always=self.prefs.changelog_always,
                               checked_by=self.account_name,
                               include_content=self.prefs.changelog_rows and self.prefs.changelog_contents,
                               on_done=ok, on_failed=fail, on_progress=progress, report_progress=True, lock=None)
        task_box.append(task)
        self.changelog_task = task

    def _record_feed(self, feed: Feed) -> None:
        """After a load or reload: log what changed in this page or database, in the background (page
        content of new and edited notes is downloaded to compare it). Never stops the load."""
        if not (self.prefs.changelog_enabled and self.prefs.changelog_feeds) or feed.saved_at or not self.source:
            return
        ws = self.workspace_nodes.get(feed.workspace_id)
        label = changelog.workspace_label(ws) if ws else feed.workspace
        source = (changelog.LockedSource(self.source, SOURCE_LOCK)
                  if self.prefs.changelog_contents else None)

        def ok(path) -> None:
            if path:
                self.show_status(f"Change log written for {feed.title} — View → Change logs (Ctrl+L).", 8000)
                if self._change_logs_open():
                    self.changelog_window.reload()

        def fail(exc: Exception) -> None:  # e.g. the log folder is not writable
            log_exception(type(exc), exc, exc.__traceback__)
            self.show_status(f"Could not write the change log: {exc}", 10000)

        self.runner.run(changelog.record_feed, feed, label, self._snapshots(), self.prefs.changelog_folder,
                        always=self.prefs.changelog_always, checked_by=self.account_name, source=source,
                        on_done=ok, on_failed=fail, lock=self.feedlog_lock)

    # ------------------------------------------------------------------ notes
    def _check_permission(self, feed: Feed) -> None:
        """Ask Notion (in the background) whether this account may add and edit notes in ``feed``."""
        if self._permission_feed_id != feed.id:  # the same database reloaded keeps its answer meanwhile
            self.feed_permission = None
        self._permission_feed_id = feed.id
        self._update_note_buttons()
        if self.offline or feed.saved_at:
            self.feed_permission = Permission(False, "Offline: saved copies can be read but not changed.")
            self._update_note_buttons()
            return

        def ok(permission) -> None:
            if self.feed is feed:
                self.feed_permission = permission
                self._update_note_buttons()

        def fail(exc: Exception) -> None:
            if self.feed is feed:
                self.feed_permission = Permission(False, f"Could not check your access: {exc}")
                self._update_note_buttons()

        check = getattr(self.source, "permission", None)
        if check is None:
            ok(Permission(False, "This sign-in method cannot add or edit notes."))
            return
        self.runner.run(check, feed, on_done=ok, on_failed=fail)

    @property
    def editing(self) -> bool:
        return bool(self.editor.winfo_ismapped() or self.editor.winfo_manager())

    def _update_note_buttons(self) -> None:
        perm = self.feed_permission
        can = bool(self.feed and perm and perm.can_write and not self.offline and not self.editing)
        entry = self._current_entry()
        self.new_note_btn.state(["!disabled"] if can else ["disabled"])
        self.edit_btn.state(["!disabled"] if can and entry is not None else ["disabled"])
        reason = perm.reason if perm and not perm.can_write else ""
        if reason:
            self.access_label.configure(text=" Read only", image=self.icons.spec("lock", "muted"), compound="left")
        else:
            self.access_label.configure(text="", image="")
        self.access_reason = reason
        if self.manage_window is not None and self.manage_window.winfo_exists():
            self.manage_window.refresh_access()

    def new_note(self) -> None:
        if not (self.feed and self.feed_permission and self.feed_permission.can_write) or self.editing:
            if self.feed_permission and self.feed_permission.reason:
                self.show_status(self.feed_permission.reason, 10000)
            return
        self.editor.start_new(self.feed)
        self._enter_editor()

    def edit_note(self) -> None:
        entry = self._current_entry()
        if not (entry and self.feed and self.feed_permission and self.feed_permission.can_write) or self.editing:
            if self.feed_permission and self.feed_permission.reason:
                self.show_status(self.feed_permission.reason, 10000)
            return
        if not entry.body_loaded:  # open the editor once the page content is here
            self.edit_when_loaded = entry.id
            self.show_status("Loading the note's page content…")
            self._ensure_body(entry)
            return
        self.editor.start_edit(self.feed, entry)
        self._enter_editor()

    def _enter_editor(self) -> None:
        self.reader.pack_forget()
        self.editor.pack(fill="both", expand=True)
        self.hover.hide()
        self._set_list_enabled(False)  # one note at a time: save or cancel first
        self._update_note_buttons()

    def _set_list_enabled(self, on: bool) -> None:
        self.cards.canvas.configure(state="normal" if on else "disabled")
        self.list_area.configure(cursor="" if on else "arrow")
        self._list_locked = not on

    def _confirm_leave_editor(self) -> bool:
        if not self.editing or not self.editor.dirty:
            return True
        return messagebox.askyesno("Unsaved changes", "Discard the changes to this note?", parent=self.root)

    def _leave_editor(self, force: bool = False) -> None:
        if not force and not self._confirm_leave_editor():
            return
        self.editor.pack_forget()
        self.reader.pack(fill="both", expand=True)
        self.editor.dirty = False
        self._set_list_enabled(True)
        self._update_note_buttons()

    def _save_note(self, draft) -> None:
        feed, entry, source = self.feed, self.editor.entry, self.source
        if not (feed and source):
            return
        self.editor.set_busy(True)

        def save():
            return source.update_note(feed, entry, draft) if entry else source.create_note(feed, draft)

        def ok(page_id) -> None:
            self._leave_editor(force=True)
            self.show_status(f"Saved “{draft.title.strip()}” to Notion.", 8000)
            self.select_after_load = page_id or (entry.id if entry else "")
            self.load_feed(feed.id)

        def fail(exc: Exception) -> None:
            self.editor.set_busy(False)
            log_exception(type(exc), exc, exc.__traceback__)
            messagebox.showwarning("Could not save the note", str(exc), parent=self.root)

        self.runner.run(save, on_done=ok, on_failed=fail)

    def _add_manage_items(self, menu: tk.Menu, entry: Entry) -> None:
        """Duplicate, Set a field and Delete, acting on the ticked notes (or else this one)."""
        state = "normal" if not self._manage_reason() else "disabled"
        many = len(self._targets())
        menu.add_command(label="Duplicate note", command=lambda: self.duplicate_note(entry), state=state)
        menu.add_command(label=f"Set a field on {notes_word(many)}…" if many > 1 else "Set a field…",
                         command=lambda: self.set_field_on(), state=state)
        menu.add_command(label=f"Delete {notes_word(many)}…" if many > 1 else "Delete note…",
                         command=lambda: self.delete_notes(), state=state)

    # ----------------------------------------------------------- manage notes
    def _manage_reason(self) -> str:
        """Why notes cannot be deleted, duplicated or changed in bulk now ("" when they can)."""
        if self.editing:
            return "Save or cancel the note you are editing first."
        perm = can_manage(self.feed, self.feed_permission, self.offline)
        return "" if perm.can_write else perm.reason

    def _targets(self) -> list[Entry]:
        """The notes an action applies to: the ticked ones, or else the selected note."""
        if not self.feed:
            return []
        ticked = [e for e in self.feed.entries if e.id in self.checked]
        entry = self._current_entry()
        return ticked or ([entry] if entry else [])

    def _can_manage(self) -> bool:
        reason = self._manage_reason()
        if reason:
            self.show_status(reason, 10000)
        return not reason

    def duplicate_note(self, entry: Optional[Entry] = None) -> None:
        """Open a copy of a note in the editor, as a new note (saved to Notion when you press Save)."""
        entry = entry or self._current_entry()
        if not (entry and self.feed and self._can_manage()):
            return
        if not entry.body_loaded:  # copy the page content too: wait for it
            self.copy_when_loaded = entry.id
            self.show_status("Loading the note's page content…")
            self._ensure_body(entry)
            return
        if self.table.exists(entry.id):
            self.table.selection_set(entry.id)
        self.editor.start_copy(self.feed, entry)
        self._enter_editor()

    def _confirm_delete(self, entries: list[Entry]) -> bool:
        return messagebox.askyesno("Delete notes", delete_question(entries), icon="warning", default="no",
                                   parent=self.root)

    def delete_notes(self, entries: Optional[list[Entry]] = None) -> None:
        """Move notes to Notion's Trash, after asking."""
        entries = entries if entries is not None else self._targets()
        feed, source = self.feed, self.source
        if not (entries and feed and source and self._can_manage()) or not self._confirm_delete(entries):
            return

        def ok(count) -> None:
            self.show_status(f"Moved {notes_word(count)} to Notion's Trash.", 8000)
            self.load_feed(feed.id)

        self.show_status(f"Deleting {notes_word(len(entries))}…")
        self.runner.run(source.delete_notes, feed, entries, on_done=ok,
                        on_failed=self._on_error("Could not delete the notes"))

    def set_field_on(self, entries: Optional[list[Entry]] = None) -> None:
        """Give one field the same value on several notes (asks which field and value)."""
        entries = entries if entries is not None else self._targets()
        feed, source = self.feed, self.source
        if not (entries and feed and source and self._can_manage()):
            return
        picked = SetFieldDialog(self.root, feed, len(entries)).show()
        if not picked:
            return
        name, value = picked

        def ok(count) -> None:
            shown = f"“{value}”" if value else "empty"
            self.show_status(f"Set {name} to {shown} on {notes_word(count)}.", 8000)
            self.select_after_load = entries[0].id if len(entries) == 1 else ""
            self.load_feed(feed.id)

        self.show_status(f"Saving {name} on {notes_word(len(entries))}…")
        self.runner.run(source.set_field, feed, entries, name, value, on_done=ok,
                        on_failed=self._on_error("Could not change the notes"))

    def open_manage_notes(self) -> Optional[ManageNotesWindow]:
        if not self.feed:
            return None
        if self.feed.kind != "database":
            messagebox.showinfo("Manage notes", can_manage(self.feed, Permission(True)).reason, parent=self.root)
            return None
        if self.manage_window is None or not self.manage_window.winfo_exists():
            self.manage_window = ManageNotesWindow(self.root, self.feed, delete=self.delete_notes,
                                                   duplicate=self.duplicate_note, set_field=self.set_field_on,
                                                   reason=self._manage_reason)
        self.manage_window.deiconify()
        self.manage_window.lift()
        self.manage_window.focus_set()
        return self.manage_window

    def _cards_menu(self, item_id, event) -> None:
        entry = self._entry(item_id) if item_id else None
        menu = tk.Menu(self.root, tearoff=False)
        perm_ok = bool(self.feed_permission and self.feed_permission.can_write and not self.offline)
        if entry:
            menu.add_command(label="Edit note", accelerator="F2", command=self.edit_note,
                             state="normal" if perm_ok else "disabled")
        menu.add_command(label="New note", accelerator="Ctrl+N", command=self.new_note,
                         state="normal" if perm_ok else "disabled")
        if entry:
            self._add_manage_items(menu, entry)
            menu.add_separator()
            menu.add_command(label="Open in Notion", command=lambda: webbrowser.open(entry.url),
                             state="normal" if entry.url else "disabled")
            menu.add_command(label="Copy title", command=lambda: self._copy(entry.title, "Title"))
            menu.add_command(label="Copy link", command=lambda: self._copy(entry.url),
                             state="normal" if entry.url else "disabled")
        if entry or self.shown:
            menu.add_separator()
        if entry:
            menu.add_command(label="Untick (not exported)" if entry.id in self.checked else "Tick for export",
                             accelerator="" if entry.id in self.checked else "Space",
                             command=lambda: self._toggle(entry.id))
        if self.shown:
            menu.add_command(label="Tick all shown", command=lambda: self._set_ticks(self.shown, True))
            menu.add_command(label="Untick all", command=lambda: self._set_ticks(self.feed.entries, False))
        theming.style_menu(menu).tk_popup(event.x_root, event.y_root)

    # ---------------------------------------------------------------- offline
    def _offline_info(self) -> str:
        feeds = self.offline_store.saved_feeds(self.account_name) if self.account_name else []
        return (f"{len(feeds)} page(s) or database(s) saved for this account · "
                f"{size_text(self.offline_store.size_bytes())} on disk\n{self.offline_store.path}")

    def save_for_offline(self, quiet: bool = False) -> None:
        """Download every note's page content of the current feed into the offline library."""
        if not (self.feed and isinstance(self.source, CachedSource)) or self.offline_task:
            return
        if not self.prefs.offline_enabled:
            messagebox.showinfo("Save for offline use", "Offline copies are switched off in Settings → Offline.",
                                parent=self.root)
            return
        if self.offline or self.feed.saved_at:
            if not quiet:
                messagebox.showinfo("Save for offline use",
                                    "You are offline. Press F5 to reconnect, then try again.", parent=self.root)
            return
        feed, source = self.feed, self.source

        def run(progress, cancelled):
            return source.save_for_offline(feed, progress, cancelled, lock=SOURCE_LOCK)

        def on_progress(done: int, total: int, text: str) -> None:
            if text:
                self.show_status(f"Saving for offline use: {done + 1} of {total} — {text}")

        def ok(count) -> None:
            self.offline_task = None
            self.show_status(f"Saved the page content of {count} of {len(feed.entries)} note(s) for offline use."
                             + (" The connection was lost; the rest can be saved later." if source.offline else ""),
                             10000)
            self._show_connection()

        def fail(exc: Exception) -> None:
            self.offline_task = None
            self._on_error("Could not save for offline use")(exc)

        self.offline_task = self.runner.run(run, on_done=ok, on_failed=fail, on_progress=on_progress,
                                            report_progress=True, lock=None)

    def open_offline_library(self) -> OfflineWindow:
        account = self.account_name or self.offline_store.get_meta("last_account")
        return OfflineWindow(self.root, self.offline_store, account,
                             open_feed=self.load_feed if self.source else None)

    def _change_logs_open(self) -> bool:
        return self.changelog_window is not None and bool(self.changelog_window.winfo_exists())

    def open_change_logs(self) -> ChangeLogWindow:
        if self._change_logs_open():
            self.changelog_window.reload()
        else:
            ws = self.workspace_nodes.get(self.feed.workspace_id) if self.feed else None
            self.changelog_window = ChangeLogWindow(
                self.root, self.prefs.changelog_folder, workspace=changelog.workspace_label(ws) if ws else "",
                font_size=self.prefs.preview_font_size, open_settings=lambda: self.open_settings("Change log"))
        self.changelog_window.deiconify()
        self.changelog_window.lift()
        return self.changelog_window

    def _clear_recent(self) -> None:
        self.recent.clear_unpinned()
        self._save_recent()

    def _clear_filters(self) -> None:
        self.settings.set("filters", {})
        self.filter_panel.clear()

    # ----------------------------------------------------------------- recent
    def _save_recent(self) -> None:
        self.settings.set("recent_sources", self.recent.to_json())
        self._rebuild_recent()

    def _remember_recent(self, feed: Feed) -> None:
        ws = self.workspace_nodes.get(feed.workspace_id)
        self.recent.touch(feed.url, feed.title, feed.workspace or (ws.title if ws else ""), feed.kind,
                          workspace_id=feed.workspace_id, is_guest=ws.is_guest if ws else None)
        self._save_recent()

    def _update_recent_workspaces(self) -> None:
        """Refresh workspace names / guest flags of recent items from the loaded workspace list."""
        changed = False
        for item in self.recent:
            ws = self.workspace_nodes.get(item.workspace_id)
            if ws and (item.workspace != ws.title or item.is_guest != ws.is_guest):
                item.workspace, item.is_guest = ws.title, ws.is_guest
                changed = True
        if changed:
            self._save_recent()

    def _rebuild_recent(self) -> None:
        tree = self.recent_tree
        tree.delete(*tree.get_children())
        self.recent_urls: dict[str, str] = {}
        if not len(self.recent):
            tree.insert("", "end", text="Pages and databases you open appear here.", tags=("hint",))
            tree.tag_configure("hint", foreground=theming.current().side_muted)
            return
        for g, group in enumerate(self.recent.groups()):
            top = tree.insert("", "end", iid=f"ws{g}", open=True,
                              text=f" {group.name}" + ("  (guest)" if group.is_guest else ""))
            self._set_tree_icon(tree, top, "folder" if group.key == UNKNOWN_WORKSPACE else "workspace")
            for n, item in enumerate(group.items):
                iid = f"r{g}_{n}"
                tree.insert(top, "end", iid=iid, text=f" {item.label}", values=(short_time(item.opened_at),))
                # Pinned items show a pin instead of the page / database icon.
                self._set_tree_icon(tree, iid, "pin" if item.pinned else
                                    ("database" if item.kind == "database" else "page"))
                self.recent_urls[iid] = item.url
        self._fit_recent_times()

    def _fit_recent_times(self) -> None:
        """Make the time column as wide as its longest time (at this screen's text size), so it is never
        cut off; the page names take the rest of the width."""
        tree = self.recent_tree
        style = ttk.Style()
        spec = style.lookup("Sidebar.Treeview", "font") or style.lookup("Treeview", "font") or "TkDefaultFont"
        try:
            font = tkfont.nametofont(str(spec))
        except tk.TclError:
            font = tkfont.Font(root=self.root, font=spec)  # a font description rather than a named font
        times = [tree.set(iid, "when") for top in tree.get_children() for iid in tree.get_children(top)]
        width = max((font.measure(t) for t in times), default=0) + font.measure("00")
        tree.column("when", width=width, minwidth=width)

    def _set_tree_icon(self, tree: ttk.Treeview, iid: str, name: str) -> None:
        self.tree_icons[(str(tree), iid)] = name
        tree.item(iid, image=self.icons.image(name, theming.current().side_muted))

    def _refresh_tree_icons(self) -> None:
        """Recolour the workspace and recent trees' icons for a new theme."""
        if not hasattr(self, "recent_tree"):
            return
        trees = {str(t): t for t in (self.recent_tree, self.guest_tree, self.ws_tree)}
        for (tree_name, iid), name in list(self.tree_icons.items()):
            tree = trees.get(tree_name)
            if tree is None or not tree.exists(iid):
                del self.tree_icons[(tree_name, iid)]
                continue
            tree.item(iid, image=self.icons.image(name, theming.current().side_muted))

    def _tick_recent(self) -> None:
        """Keep the 'opened … ago' times current."""
        try:
            self._rebuild_recent()
            self.root.after(60_000, self._tick_recent)
        except tk.TclError:
            pass

    def _on_recent_activate(self, _event=None):
        url = self.recent_urls.get(self.recent_tree.focus())
        if url:
            self.url_var.set(url)
            self.load_from_url()
            return "break"
        return None

    def _recent_menu(self, event) -> None:
        iid = self.recent_tree.identify_row(event.y)
        url = self.recent_urls.get(iid)
        menu = tk.Menu(self.root, tearoff=False)
        if url:
            self.recent_tree.selection_set(iid)
            self.recent_tree.focus(iid)
            entry = self.recent.find(url)
            menu.add_command(label="Open", command=self._on_recent_activate)
            menu.add_command(label="Unpin" if entry and entry.pinned else "Pin to top",
                             command=lambda: (self.recent.toggle_pin(url), self._save_recent()))
            menu.add_command(label="Open in Notion", command=lambda: webbrowser.open(url))
            menu.add_command(label="Copy title", command=lambda: self._copy(entry.label if entry else url, "Title"))
            menu.add_command(label="Copy link", command=lambda: self._copy(url))
            menu.add_separator()
            menu.add_command(label="Remove from list", command=lambda: (self.recent.remove(url), self._save_recent()))
        menu.add_command(label="Clear unpinned", command=lambda: (self.recent.clear_unpinned(), self._save_recent()),
                         state="normal" if any(not i.pinned for i in self.recent) else "disabled")
        theming.style_menu(menu).tk_popup(event.x_root, event.y_root)

    # ----------------------------------------------------------------- layout
    def toggle_sidebar(self) -> None:
        self.sidebar_var.set(not self.sidebar_var.get())
        self._apply_sidebar()

    def _apply_sidebar(self) -> None:
        """Show or hide the sidebar, as View > Show sidebar says (remembered for next time)."""
        on = self.sidebar_var.get()
        self.settings.set("sidebar_visible", on)
        shown = str(self.sidebar_panel) in self.panes.panes()
        if on and not shown:
            self.panes.insert(0, self.sidebar_panel, weight=0)
            self.root.update_idletasks()
            self.panes.sashpos(0, self.sidebar_panel.winfo_reqwidth())
        elif not on and shown:
            self.panes.forget(self.sidebar_panel)

    def reset_layout(self) -> None:
        """View > Reset layout: the sidebar shown at its first width, every pane split as on first start,
        and the window back to its first size in the middle of the screen."""
        self.sidebar_var.set(True)
        self._apply_sidebar()
        self.root.state("normal")
        width, height = (int(n) for n in WINDOW_SIZE.split("x"))
        x = max(0, (self.root.winfo_screenwidth() - width) // 2)
        y = max(0, (self.root.winfo_screenheight() - height) // 2)
        self.root.geometry(f"{WINDOW_SIZE}+{x}+{y}")
        self.root.update_idletasks()
        self.panes.sashpos(0, self.sidebar_panel.winfo_reqwidth())
        # Sidebar sections share their height 1 : 2 : 1 (Recent, Guest workspaces, Workspaces);
        # the note list and the open note share theirs 2 : 3.
        tall = self.sidebar_sections.winfo_height()
        self.sidebar_sections.sashpos(0, tall // 4)
        self.sidebar_sections.sashpos(1, tall * 3 // 4)
        self.note_split.sashpos(0, self.note_split.winfo_width() * 2 // 5)
        self.show_status("Layout reset.", 3000)

    def _about(self) -> AboutWindow:
        return AboutWindow(self.root, self.account_name, str(self.settings.path), self.icons,
                           open_guide=self.open_guide)

    def close(self) -> None:
        if not self._confirm_leave_editor():
            return
        self.settings.set("geometry", self.root.geometry())
        self.housekeeping()
        self.updater.on_close()  # an update waiting to be installed starts installing once the app has closed
        self.runner.close()
        self.root.destroy()


# ---------------------------------------------------------------- helpers
def _round_photo(master: tk.Misc, data: bytes, size: int):
    """A picture cut to a smooth circle ``size`` pixels across, as a Tk image (None without Pillow, or unreadable)."""
    try:
        import io
        from PIL import Image, ImageDraw, ImageOps, ImageTk
    except ImportError:
        return None
    try:
        image = ImageOps.fit(Image.open(io.BytesIO(data)).convert("RGBA"), (size, size), Image.LANCZOS)
    except Exception:
        return None
    big = size * 4  # draw the mask large and shrink it, for a smooth edge
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, big - 1, big - 1), fill=255)
    image.putalpha(mask.resize((size, size), Image.LANCZOS))
    return ImageTk.PhotoImage(image, master=master)


def _saved_when(iso: str) -> str:
    return iso.replace("T", " ")[:16]


def _note(text: str) -> Block:
    return Block(type="paragraph", rich_text=[RichText(text, italic=True)])


def _placeholder(entry: ttk.Entry, var: tk.StringVar, text: str, style: str = "TEntry",
                 hint_style: str = "Hint.TEntry") -> None:
    """Grey hint text shown while the entry is empty and unfocused (ttk has no placeholder option)."""
    def show(_e=None) -> None:
        if not var.get():
            entry.configure(style=hint_style)
            var.set(text)

    def hide(_e=None) -> None:
        if var.get() == text and str(entry.cget("style")) == hint_style:
            var.set("")
            entry.configure(style=style)

    entry.bind("<FocusIn>", hide, add="+")
    entry.bind("<FocusOut>", show, add="+")
    show()


def _real_text(var: tk.StringVar) -> str:
    """Entry text without the placeholder hint."""
    text = var.get()
    return "" if text in (URL_HINT, FILTER_HINT) else text


def _open_path(path: Path) -> None:
    if hasattr(os, "startfile"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        webbrowser.open(path.as_uri())


def _enable_dpi_awareness() -> None:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass


def _use_system_certificates() -> None:
    """Trust the Windows certificate store, so HTTPS works behind corporate TLS inspection."""
    try:
        import truststore
        truststore.inject_into_ssl()
    except Exception:
        pass


def _apply_icon(root: tk.Tk) -> None:
    """High-resolution window/taskbar icon for the main window and every dialog.

    iconphoto gets every size (largest first) so Tk can pick a sharp one for
    each use; on Windows the main window additionally gets the 256 px icon
    as its "big" icon (Alt+Tab, Task View, taskbar), which Tk caps at 32 px.
    """
    try:
        if sys.platform == "win32":
            root.iconbitmap(default=str(ICON_ICO))
        images = [tk.PhotoImage(master=root, file=str(p)) for p in icon_pngs(256)]
        if images:
            root._icon_images = images  # type: ignore[attr-defined]  # keep the images alive
            root.iconphoto(True, *images)
    except tk.TclError:
        pass
    if sys.platform == "win32":
        def hires(_event=None) -> None:
            try:
                import ctypes
                set_hires_window_icon(ctypes.windll.user32.GetParent(root.winfo_id()))
            except (tk.TclError, OSError):
                pass
        root.after_idle(hires)
        root.bind("<Map>", lambda e: hires() if e.widget is root else None, add="+")


def main() -> int:
    _use_system_certificates()
    _enable_dpi_awareness()
    set_windows_app_id()
    root = tk.Tk()
    _apply_icon(root)

    def report(exc_type, exc, tb) -> None:
        path = log_exception(exc_type, exc, tb)
        if sys.stderr:
            sys.__excepthook__(exc_type, exc, tb)
        messagebox.showerror("Unexpected error", f"{exc_type.__name__}: {exc}\n\nDetails were saved to:\n{path}",
                             parent=root)

    root.report_callback_exception = report
    app = App(root)  # applies the saved theme
    root.after(100, app.start)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
