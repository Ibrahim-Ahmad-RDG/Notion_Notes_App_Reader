"""Main application window."""
from __future__ import annotations

import json
import threading
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QItemSelection, QSettings, QSize, Qt, QTimer, QUrl
from PyQt6.QtGui import (QAction, QActionGroup, QDesktopServices, QGuiApplication, QImage, QKeySequence, QPainter,
                         QPainterPath, QPixmap, QShortcut)
from PyQt6.QtWidgets import (
    QAbstractItemView, QDialog, QDockWidget, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMainWindow, QMenu, QMessageBox, QProgressDialog, QPushButton, QSizePolicy, QSplitter, QTableView,
    QListView, QStackedWidget, QTextBrowser, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from notion_feed_reader import APP_NAME, __version__, auth, avatar, changelog
from notion_feed_reader.export import FORMATS, run_export, safe_filename
from notion_feed_reader import feed_view, themes
from notion_feed_reader.export.html import entry_to_html_fragment
from notion_feed_reader.feed_view import HOVER_MAX_BLOCKS, START_HINT, START_TITLE, display_entry, filters_from_json, filters_to_json
from notion_feed_reader.models import Block, Entry, Feed, RichText, TreeNode
from notion_feed_reader.notion import AuthError, NetworkError
from notion_feed_reader.offline import CachedSource, open_store
from notion_feed_reader.notion.ids import extract_id, page_url
from notion_feed_reader.errors import log_dir, log_exception
from notion_feed_reader.preferences import Preferences
from notion_feed_reader.recent import RecentList, relative_time, short_time
from notion_feed_reader.ui.about_dialog import AboutDialog
from notion_feed_reader.ui.manage_dialog import ManageNotesDialog, SetFieldDialog
from notion_feed_reader.ui.changelog_dialog import ChangeLogDialog
from notion_feed_reader.ui.entries_model import ENTRY_ROLE, EntriesModel, EntriesProxy
from notion_feed_reader.ui.export_dialog import ExportDialog
from notion_feed_reader.ui.filter_panel import FilterPanel
from notion_feed_reader.ui.guide_dialog import GuideDialog
from notion_feed_reader.ui.hover import HoverController
from notion_feed_reader.ui.offline_dialog import OfflineDialog, size_text
from notion_feed_reader.ui.note_cards import NoteCardDelegate
from notion_feed_reader.ui.updates_ui import UpdateBanner, UpdateController
from notion_feed_reader.ui.note_editor import NoteEditorPanel
from notion_feed_reader.ui import icons
from notion_feed_reader.ui.remote_images import ImageLoader, ImageTextBrowser
from notion_feed_reader.notes import Permission, can_manage, delete_question, notes_word
from notion_feed_reader.ui.settings_dialog import SettingsDialog
from notion_feed_reader.ui.theming import ThemeManager, preview_css, sidebar_palette
from notion_feed_reader.ui.login_dialog import LoginDialog, clear_browser_session
from notion_feed_reader.ui.workers import SOURCE_LOCK, Task, TaskRunner

NODE_ROLE = Qt.ItemDataRole.UserRole
# The first-start layout, which View > Reset layout goes back to.
WINDOW_SIZE = (1400, 860)
SIDEBAR_WIDTH = 300
SIDEBAR_SECTION_SIZES = [200, 240, 200]  # Recent, Guest workspaces, Workspaces
NOTE_SPLIT_SIZES = [400, 800]  # note list, open note
PLACEHOLDER = "__placeholder__"


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(*WINDOW_SIZE)
        self.settings = QSettings()
        self.runner = TaskRunner(self)
        self.source = None
        self.creds: Optional[auth.Credentials] = None
        self.account_name = ""
        self.feed: Optional[Feed] = None
        self.loading_bodies: set = set()  # in-flight loads: id(entry) for entries, page id for tree previews
        self.page_previews: dict[str, list] = {}   # page id -> blocks, for workspace-tree hover
        self.hover_nodes: dict[str, TreeNode] = {}
        self.workspace_nodes: dict[str, TreeNode] = {}  # workspace id -> node (name, guest flag)
        self.changelog_task: Optional[Task] = None      # change-log check running after a refresh
        self.changelog_dialog: Optional[ChangeLogDialog] = None
        self.feedlog_lock = threading.Lock()  # one feed change-log check at a time (same snapshot files)
        self.offline_store = open_store(log_dir())       # offline library (SQLite)
        self.offline_task: Optional[Task] = None         # "Save for offline use" download
        self.feed_permission: Optional[Permission] = None  # may this account add/edit notes in the feed?
        self.select_after_load = ""                      # note to select once the feed reloads (after saving)
        self.edit_when_loaded = ""                       # note to open in the editor once its content loads
        self.copy_when_loaded = ""                       # note to duplicate once its content loads
        self.manage_dialog: Optional[ManageNotesDialog] = None
        self.notion_photo: Optional[bytes] = None        # your Notion profile photo, fetched after signing in
        self.prefs = Preferences.load(self._qget)
        self.export_options = self.prefs.export_options

        self._build_actions()
        self._build_workspace_dock()
        self._build_central()
        self.theme_manager = ThemeManager(self.prefs.theme, self)
        self.theme_manager.changed.connect(self._on_theme_changed)
        self.hover = HoverController(self, self._hover_key, self._hover_html)
        self._on_theme_changed(self.theme_manager.theme)
        self.hover.enabled = self.act_hover.isChecked()
        self.hover.set_delay(self.prefs.hover_delay_ms)
        self.hover.watch(self.table)
        self.hover.watch(self.tree)
        self.hover.watch(self.guest_tree)
        self.user_label = QLabel("Not signed in")
        self.statusBar().addPermanentWidget(self.user_label)
        self._set_signed_in(False)
        self._show_account("", "")

        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)

    # ------------------------------------------------------------------ build
    def _build_actions(self) -> None:
        self.act_login = QAction("Sign in…", self, triggered=self.sign_in)
        self.act_logout = QAction("Sign out", self, triggered=self.sign_out)
        self.act_refresh = QAction("Refresh workspaces", self, triggered=self.refresh_workspaces,
                                   shortcut=QKeySequence("F5"))
        self.act_reload = QAction("Reload feed", self, triggered=self.reload_feed,
                                  shortcut=QKeySequence("Ctrl+R"))
        self.act_export = QAction("Export…", self, triggered=self.export, shortcut=QKeySequence("Ctrl+E"))
        self.act_settings = QAction("Settings…", self, triggered=self.open_settings, shortcut=QKeySequence("Ctrl+,"))
        self.act_changelog = QAction("Change logs…", self, triggered=self.open_change_logs,
                                     shortcut=QKeySequence("Ctrl+L"))
        self.act_new_note = QAction("New note", self, triggered=self.new_note, shortcut=QKeySequence("Ctrl+N"))
        self.act_edit_note = QAction("Edit note", self, triggered=self.edit_note, shortcut=QKeySequence("F2"))
        self.act_duplicate = QAction("Duplicate note", self, triggered=lambda: self.duplicate_note())
        self.act_delete = QAction("Delete note…", self, triggered=lambda: self.delete_notes())
        self.act_set_field = QAction("Set a field…", self, triggered=lambda: self.set_field_on())
        self.act_manage = QAction("Manage notes…", self, triggered=self.open_manage_notes,
                                  shortcut=QKeySequence("Ctrl+Shift+M"))
        for action in (self.act_new_note, self.act_edit_note, self.act_duplicate, self.act_delete,
                       self.act_set_field, self.act_manage):
            action.setEnabled(False)
        self.act_save_offline = QAction("Save for offline use", self, triggered=lambda: self.save_for_offline(),
                                        shortcut=QKeySequence("Ctrl+Shift+S"))
        self.act_offline_library = QAction("Offline library…", self, triggered=self.open_offline_library,
                                           shortcut=QKeySequence("Ctrl+Shift+O"))
        self.act_sidebar = QAction("Show sidebar", self, checkable=True, shortcut=QKeySequence("Ctrl+\\"))
        self.act_sidebar.setChecked(self.settings.value("sidebar_visible", True, type=bool))
        self.act_sidebar.toggled.connect(self._set_sidebar_visible)
        self.act_reset_layout = QAction("Reset layout", self, triggered=self.reset_layout)

        file_menu = self.menuBar().addMenu("&File")
        file_menu.addActions([self.act_login, self.act_logout])
        file_menu.addAction(QAction("Account && login options…", self,
                                    triggered=lambda: self.open_settings("Account")))
        file_menu.addSeparator()
        file_menu.addAction(self.act_export)
        file_menu.addAction(self.act_save_offline)
        file_menu.insertActions(file_menu.actions()[0] if file_menu.actions() else None,
                                [self.act_new_note, self.act_edit_note, self.act_duplicate, self.act_delete,
                                 self.act_set_field, self.act_manage])
        file_menu.insertSeparator(file_menu.actions()[6])
        file_menu.addSeparator()
        file_menu.addAction(self.act_settings)
        file_menu.addSeparator()
        file_menu.addAction(QAction("E&xit", self, triggered=self.close, shortcut=QKeySequence("Ctrl+Q")))
        self.act_markdown = QAction("Format Markdown typed in Notion text", self, checkable=True)
        self.act_markdown.setChecked(self.prefs.interpret_markdown)
        self.act_markdown.toggled.connect(self._on_markdown_toggled)
        self.act_hover = QAction("Preview on hover", self, checkable=True)
        self.act_hover.setChecked(self.prefs.hover_preview)
        self.act_hover.toggled.connect(self._on_hover_toggled)
        view_menu = self.menuBar().addMenu("&View")
        view_menu.addActions([self.act_refresh, self.act_reload])
        view_menu.addSeparator()
        view_menu.addActions([self.act_sidebar, self.act_reset_layout])
        view_menu.addSeparator()
        view_menu.addAction(self.act_changelog)
        view_menu.addAction(self.act_offline_library)
        view_menu.addSeparator()
        view_menu.addActions([self.act_markdown, self.act_hover])
        view_menu.addSeparator()
        theme_menu = view_menu.addMenu("&Theme")
        self.theme_group = QActionGroup(self)
        self.theme_group.setExclusive(True)
        current = self.prefs.theme
        self.theme_actions: dict[str, QAction] = {}
        for key, label in themes.CHOICES:
            action = QAction(label, self, checkable=True)
            action.setChecked(key == current)
            action.triggered.connect(lambda _=False, k=key: self.set_theme(k))
            self.theme_group.addAction(action)
            theme_menu.addAction(action)
            self.theme_actions[key] = action
            if key == themes.SYSTEM:
                theme_menu.addSeparator()
        help_menu = self.menuBar().addMenu("&Help")
        help_menu.addAction(QAction("Getting started guide", self, triggered=lambda: self.open_guide(),
                                    shortcut=QKeySequence("F1")))
        self.act_check_updates = QAction("Check for updates…", self, triggered=lambda: self.updater.check(True))
        help_menu.addAction(self.act_check_updates)
        help_menu.addSeparator()
        help_menu.addAction(QAction("About", self, triggered=self._about))

    def _build_workspace_dock(self) -> None:
        dock = QDockWidget("Workspaces", self)
        self.dock = dock
        dock.setObjectName("workspaces_dock")
        dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        dock.setTitleBarWidget(QWidget())  # no title strip: the sidebar is part of the window
        w = QWidget()
        w.setObjectName("sidebar")
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        w.setAutoFillBackground(True)
        self.sidebar = w

        # Who is signed in, and the big New note button.
        self.avatar = QLabel("")
        self.avatar.setObjectName("avatar")
        self.avatar.setFixedSize(32, 32)
        self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.side_name = QLabel("Not signed in")
        self.side_name.setStyleSheet("font-weight: 600;")
        self.side_email = QLabel("")
        self.side_email.setProperty("muted", True)
        self.side_email.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)  # long: shortened
        self.side_email.hide()
        self.side_detail = QLabel("")
        self.side_detail.setProperty("muted", True)
        who = QVBoxLayout()
        who.setSpacing(0)
        who.addWidget(self.side_name)
        who.addWidget(self.side_email)
        who.addWidget(self.side_detail)
        account = QHBoxLayout()
        account.setSpacing(10)
        account.addWidget(self.avatar)
        account.addLayout(who, 1)
        self.new_note_btn = QPushButton("+   New note")
        self.new_note_btn.setObjectName("newNote")
        self.new_note_btn.setToolTip("Add a note to this page or database (Ctrl+N)")
        self.new_note_btn.clicked.connect(self.new_note)
        self.new_note_btn.setEnabled(False)

        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("Paste a Notion link…")
        self.url_edit.returnPressed.connect(self.load_from_url)
        load_btn = QPushButton("Load")
        load_btn.clicked.connect(self.load_from_url)

        row = QHBoxLayout()
        row.addWidget(self.url_edit, 1)
        row.addWidget(load_btn)

        # Recent: pages and databases you opened, grouped by workspace like the tree below.
        self.recent = RecentList.from_json(self._saved_recent(), self.prefs.recent_limit)
        self.recent_tree = QTreeWidget()
        self.recent_tree.setHeaderHidden(True)
        self.recent_tree.setColumnCount(2)
        self.recent_tree.setRootIsDecorated(True)
        self.recent_tree.itemDoubleClicked.connect(self._on_recent_activated)
        self.recent_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.recent_tree.customContextMenuRequested.connect(self._recent_menu)
        self._recent_timer = QTimer(self, interval=60_000, timeout=self._rebuild_recent)
        self._recent_timer.start()

        # Guest workspaces (other organisations' workspaces you were invited to) and your own workspaces.
        self.guest_tree = QTreeWidget()
        self.tree = QTreeWidget()
        for tree in (self.guest_tree, self.tree):
            tree.setHeaderHidden(True)
            tree.itemExpanded.connect(self._on_tree_expanded)
            tree.itemDoubleClicked.connect(self._on_tree_activated)
            tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            tree.customContextMenuRequested.connect(lambda pos, t=tree: self._tree_menu(pos, t))

        hint = QLabel("Double-click a page or database to load it. Guest workspaces "
                      "show only the pages and databases shared with you.")
        hint.setWordWrap(True)
        hint.setProperty("muted", True)
        hint.setStyleSheet("font-size: 8pt; padding: 0 4px;")

        def section(title: str, widget: QWidget, button: Optional[QToolButton] = None) -> QWidget:
            box = QWidget()
            lay = QVBoxLayout(box)
            lay.setContentsMargins(0, 4, 0, 0)
            lay.setSpacing(2)
            label = QLabel(title.upper())
            label.setProperty("section", True)
            head = QHBoxLayout()
            head.setContentsMargins(0, 0, 0, 0)
            head.addWidget(label, 1)
            if button is not None:
                head.addWidget(button)
            lay.addLayout(head)
            lay.addWidget(widget, 1)
            return box

        # Refresh workspaces: a small button on both workspace headings (also View menu, F5).
        def refresh_button() -> QToolButton:
            btn = QToolButton()
            btn.setProperty("section", True)
            btn.setToolTip("Refresh workspaces: load the workspace lists again (F5)")
            btn.clicked.connect(self.act_refresh.trigger)
            self.act_refresh.changed.connect(lambda: btn.setEnabled(self.act_refresh.isEnabled()))
            btn.setEnabled(self.act_refresh.isEnabled())
            return btn

        self.guest_refresh_btn = refresh_button()
        self.refresh_btn = refresh_button()

        split = QSplitter(Qt.Orientation.Vertical)
        self.sidebar_split = split
        split.setHandleWidth(6)
        split.addWidget(section("Recent", self.recent_tree))
        split.addWidget(section("Guest workspaces", self.guest_tree, self.guest_refresh_btn))
        split.addWidget(section("Workspaces", self.tree, self.refresh_btn))
        split.setSizes(SIDEBAR_SECTION_SIZES)

        # Offline library, change logs and settings at the foot of the sidebar.
        nav = QVBoxLayout()
        nav.setSpacing(0)
        for label, action in (("Offline library", self.act_offline_library), ("Change logs", self.act_changelog),
                              ("Settings", self.act_settings)):
            b = QPushButton(label)
            b.setProperty("nav", True)
            b.setToolTip(f"{action.text().rstrip('…')} ({action.shortcut().toString()})")
            b.clicked.connect(action.trigger)
            nav.addWidget(b)

        layout = QVBoxLayout(w)
        layout.setContentsMargins(12, 14, 12, 10)
        layout.setSpacing(10)
        layout.addLayout(account)
        layout.addWidget(self.new_note_btn)
        layout.addLayout(row)
        layout.addWidget(split, 1)
        layout.addWidget(hint)
        layout.addLayout(nav)
        dock.setWidget(w)
        self._rebuild_recent()
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
        self.resizeDocks([dock], [SIDEBAR_WIDTH], Qt.Orientation.Horizontal)
        dock.setVisible(self.act_sidebar.isChecked())

    def _build_central(self) -> None:
        """Evernote-style: the note list (cards, or the table) in the middle, the open note on the right."""
        self.feed_title = QLabel(f"<h2>{START_TITLE}</h2>")
        self.feed_title.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.feed_title.setOpenExternalLinks(True)
        self.feed_title.setWordWrap(True)

        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("Search notes…")
        self.filter_edit.setClearButtonEnabled(True)
        check_all = QPushButton("Tick shown")
        check_all.clicked.connect(lambda: self.model.set_checked(self.proxy.visible_entries(), True))
        check_none = QPushButton("Untick all")
        check_none.clicked.connect(lambda: self.model.set_checked(self.model.entries, False))
        self.tick_buttons = [check_all, check_none]
        self.count_label = QLabel("")
        self.count_label.setObjectName("countLabel")
        self.filters_btn = QToolButton()
        self.filters_btn.setText("Filters")
        self.filters_btn.setCheckable(True)
        self.filters_btn.setToolTip("Filter by the fields of this database (status, version, dates…)")
        self.filter_panel = FilterPanel()
        self.filter_panel.setVisible(False)
        self.filter_panel.set_feed(None, [])
        self.filters_btn.toggled.connect(self._on_filters_toggled)
        self.filter_panel.changed.connect(self._apply_filters)
        # Reload feed: load the open page or database again from Notion (also View menu, Ctrl+R).
        self.reload_btn = QToolButton()
        self.reload_btn.setToolTip("Reload feed: load this page or database again from Notion (Ctrl+R)")
        self.reload_btn.clicked.connect(self.act_reload.trigger)
        self.act_reload.changed.connect(lambda: self.reload_btn.setEnabled(self.act_reload.isEnabled()))
        self.reload_btn.setEnabled(self.act_reload.isEnabled())
        self.view_cards = QToolButton()
        self.view_cards.setText("Cards")
        self.view_cards.setToolTip("Show notes as cards")
        self.view_table = QToolButton()
        self.view_table.setText("Table")
        self.view_table.setToolTip("Show notes as a table with every field")
        for b in (self.view_cards, self.view_table):
            b.setCheckable(True)
            b.setAutoExclusive(True)
        self.view_cards.clicked.connect(lambda: self._set_view("cards"))
        self.view_table.clicked.connect(lambda: self._set_view("table"))

        # Hide or show the sidebar (also View menu, Ctrl+\).
        self.sidebar_btn = QToolButton()
        self.sidebar_btn.clicked.connect(self.act_sidebar.toggle)
        self.act_sidebar.toggled.connect(self._show_sidebar_tip)
        self._show_sidebar_tip(self.act_sidebar.isChecked())

        head = QHBoxLayout()
        head.addWidget(self.sidebar_btn, 0, Qt.AlignmentFlag.AlignTop)
        head.addWidget(self.feed_title, 1)
        switch = QWidget()
        switch.setObjectName("viewSwitch")
        switch.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sl = QHBoxLayout(switch)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        sl.addWidget(self.view_cards)
        sl.addWidget(self.view_table)
        bar = QHBoxLayout()
        bar.addWidget(self.filter_edit, 1)
        bar.addWidget(self.reload_btn)
        bar.addWidget(self.filters_btn)
        bar.addWidget(switch)
        counts = QHBoxLayout()
        counts.addWidget(check_all)
        counts.addWidget(check_none)
        counts.addStretch(1)
        counts.addWidget(self.count_label)

        self.model = EntriesModel(self)
        self.model.interpret_markdown = self.act_markdown.isChecked()
        self.proxy = EntriesProxy(self)
        self.proxy.setSourceModel(self.model)
        self.filter_edit.textChanged.connect(self._on_filter)
        self.model.dataChanged.connect(lambda *_: self._update_counts())

        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.selectionModel().selectionChanged.connect(self._on_selection)
        self.table.doubleClicked.connect(self._open_selected_in_notion)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._table_menu)
        copy_rows = QAction("Copy row", self.table, shortcut=QKeySequence.StandardKey.Copy,
                            triggered=lambda: self._copy_rows())
        copy_rows.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        self.table.addAction(copy_rows)

        # Cards: the same notes, the same selection, drawn like Evernote's note list.
        self.card_delegate = NoteCardDelegate(self)
        self.cards = QListView()
        self.cards.setModel(self.proxy)
        self.cards.setModelColumn(0)
        self.cards.setSelectionModel(self.table.selectionModel())
        self.cards.setItemDelegate(self.card_delegate)
        self.card_delegate.view = self.cards  # cards follow the list's width and grow to fit
        self.cards.setResizeMode(QListView.ResizeMode.Adjust)  # re-flow the cards when the pane is resized
        self.cards.setMouseTracking(True)
        self.cards.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)  # whole note, like the table
        self.cards.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.cards.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.cards.customContextMenuRequested.connect(self._cards_menu)
        self.cards.doubleClicked.connect(lambda _i: self.edit_note())
        tick_key = QShortcut(QKeySequence(Qt.Key.Key_Space), self.cards)
        tick_key.setContext(Qt.ShortcutContext.WidgetShortcut)
        tick_key.activated.connect(self._tick_current_card)
        self.list_stack = QStackedWidget()
        self.list_stack.addWidget(self.cards)
        self.list_stack.addWidget(self.table)

        middle = QWidget()
        middle.setObjectName("notePane")
        middle.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ml = QVBoxLayout(middle)
        ml.setContentsMargins(14, 10, 8, 4)
        ml.setSpacing(8)
        ml.addLayout(head)
        ml.addLayout(bar)
        ml.addWidget(self.filter_panel)
        ml.addLayout(counts)
        ml.addWidget(self.list_stack, 1)
        self.middle = middle

        # The open note: read it, or edit it in place.
        self.image_loader = ImageLoader(self)
        self.image_loader.get_source = lambda: self.source
        self.preview = ImageTextBrowser()
        self.preview.set_image_loader(self.image_loader)
        self.preview.setOpenExternalLinks(True)
        self.preview.setHtml(_start_html())
        self.access_label = QLabel("")
        self.access_label.setWordWrap(True)
        self.open_btn = QPushButton("Open in Notion")
        self.open_btn.clicked.connect(self._open_selected_in_notion)
        self.edit_btn = QPushButton("Edit")
        self.edit_btn.setProperty("primary", True)
        self.edit_btn.setToolTip("Edit this note (F2)")
        self.edit_btn.clicked.connect(self.edit_note)
        self.edit_btn.setEnabled(False)
        self.export_btn = export_btn = QPushButton("Export…")
        export_btn.setToolTip("Export notes to Markdown, HTML or Word (Ctrl+E)")
        export_btn.clicked.connect(self.export)
        reader = QWidget()
        reader.setObjectName("noteReader")
        reader.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        rl = QVBoxLayout(reader)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        rbar_box = QWidget()
        rbar_box.setObjectName("readerBar")
        rbar_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        rbar = QHBoxLayout(rbar_box)
        rbar.setContentsMargins(24, 8, 16, 8)
        rbar.addWidget(self.access_label, 1)
        rbar.addWidget(self.edit_btn)
        rbar.addWidget(self.open_btn)
        rbar.addWidget(export_btn)
        rl.addWidget(rbar_box)
        self.preview.setStyleSheet("QTextBrowser { padding: 12px 28px; }")
        rl.addWidget(self.preview, 1)
        self.editor = NoteEditorPanel()
        self.editor.text.set_image_loader(self.image_loader)
        self.editor.save_requested.connect(self._save_note)
        self.editor.cancelled.connect(self._leave_editor)
        self.note_stack = QStackedWidget()
        self.note_stack.addWidget(reader)
        self.note_stack.addWidget(self.editor)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.note_split = splitter
        splitter.addWidget(middle)
        splitter.addWidget(self.note_stack)
        splitter.setStretchFactor(1, 1)
        splitter.setHandleWidth(1)
        splitter.setSizes(NOTE_SPLIT_SIZES)

        central = QWidget()
        cl = QVBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        self.update_banner = UpdateBanner()
        cl.addWidget(self.update_banner)
        cl.addWidget(splitter)
        self.setCentralWidget(central)
        self.updater = UpdateController(self, self.update_banner, get_prefs=lambda: self.prefs,
                                        save_prefs=self._save_prefs, quit_app=self.close, runner=self.runner)
        self._set_view(str(self.settings.value("note_view", "cards")))

    def _set_view(self, view: str) -> None:
        cards = view != "table"
        self.list_stack.setCurrentWidget(self.cards if cards else self.table)
        (self.view_cards if cards else self.view_table).setChecked(True)
        self.settings.setValue("note_view", "cards" if cards else "table")

    # --------------------------------------------------------------- session
    def start(self) -> None:
        """Called once the window is shown: reuse a saved session or ask to sign in."""
        QTimer.singleShot(3000, self.updater.auto_check)  # after sign-in has started; it runs in the background
        if not self.settings.value("guide_shown", False, type=bool):
            # First run: the guide is the welcome screen, then sign in.
            self.settings.setValue("guide_shown", True)
            self.open_guide(first_run=True)
        creds = auth.load() if self.prefs.auto_sign_in else None
        if creds:
            self._connect(creds, remember=False)
        else:
            self.sign_in()

    def open_guide(self, first_run: bool = False, parent=None, section: str = "") -> None:
        """Help > Getting started guide (F1); also the first-run welcome screen."""
        dialog = GuideDialog(parent or self, first_run=first_run,
                             css=preview_css(self.theme_manager.theme, self.prefs.preview_font_size))
        if section:
            dialog.select_section(section)
        dialog.exec()
        dialog.deleteLater()

    def sign_in(self) -> None:
        """Open the sign-in window (also used to switch account)."""
        dialog = LoginDialog(self, self.prefs.login_method, self.prefs.remember_sign_in,
                             open_guide=lambda parent: self.open_guide(parent=parent, section="Sign in"))
        try:
            if dialog.exec() != LoginDialog.DialogCode.Accepted or not dialog.credentials:
                return
            if dialog.remember_me != self.prefs.remember_sign_in:  # the choice made here becomes the setting
                self.prefs.remember_sign_in = dialog.remember_me
                self.settings.setValue("remember_sign_in", dialog.remember_me)
            if dialog.remember_me:
                if not auth.save(dialog.credentials):
                    self.statusBar().showMessage("Could not store credentials in the credential manager.", 8000)
            else:
                auth.clear()
            if self.creds:
                self._reset_view()  # switching account: drop what the previous account loaded
            self._activate(dialog.credentials, dialog.display_name, reopen=not dialog.source_url)
            if dialog.source_url:
                self.url_edit.setText(dialog.source_url)
                self.load_from_url()
        finally:
            dialog.deleteLater()

    def _connect(self, creds: auth.Credentials, remember: bool) -> None:
        self.statusBar().showMessage("Connecting to Notion…")
        source = auth.make_source(creds)

        def ok(name: str) -> None:
            if remember:
                auth.save(creds)
            self._activate(creds, name, source)

        def fail(exc: Exception) -> None:
            self.statusBar().clearMessage()
            if isinstance(exc, NetworkError) and self._start_offline(creds):
                return
            if isinstance(exc, AuthError):
                auth.clear()
                QMessageBox.information(self, "Sign in again", f"{exc}")
                self.sign_in()
            else:
                QMessageBox.warning(self, "Could not reach Notion", str(exc))
                self._set_signed_in(False)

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
        self.statusBar().showMessage("Signed in.", 4000)
        self._load_notion_photo()
        self.refresh_workspaces()
        last = self.settings.value("last_source", "")
        if reopen and self.prefs.reopen_last_feed and last and not self.feed:
            self.url_edit.setText(last)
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
                self._show_connection()

        self.runner.run(avatar.fetch_notion_photo, source, on_done=ok, on_failed=lambda _exc: None)

    def _start_offline(self, creds: auth.Credentials) -> bool:
        """No connection at start-up: open the saved copies of the last account, if there are any."""
        name = self.offline_store.get_meta("last_account")
        if not name or self.offline_store.workspaces(name) is None:
            return False
        self._activate(creds, name, offline=True)
        self.statusBar().showMessage("No connection to Notion: showing the copies saved on this computer. "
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
        self.user_label.setText(text + ("  ·  ⚠ Offline: saved copies" if self.offline else ""))
        self._show_account(self.account_name, "Offline: saved copies" if self.offline else
                           ("Signed in" if mode == "session" else "Integration"))

    def _show_account(self, account: str, detail: str) -> None:
        """The sidebar's account header: initials, name, email address and how you are connected."""
        name, email = auth.split_account(account)
        letters = avatar.initials(name)
        photo = avatar.picture(self.prefs.avatar, self.prefs.avatar_file, self.notion_photo) if name else None
        pix = _round_pixmap(photo, self.avatar.width(), self.devicePixelRatioF()) if photo else None
        if pix is not None:
            self.avatar.setText("")
            self.avatar.setPixmap(pix)
        else:
            self.avatar.setPixmap(QPixmap())
            self.avatar.setText(letters)
        self.avatar.setProperty("photo", pix is not None)
        self.avatar.style().unpolish(self.avatar)
        self.avatar.style().polish(self.avatar)
        self.avatar.setVisible(bool(letters) or pix is not None)
        self.side_name.setText(name or "Not signed in")
        fm = self.side_email.fontMetrics()
        self.side_email.setText(fm.elidedText(email, Qt.TextElideMode.ElideMiddle, 220))
        self.side_email.setToolTip(email)
        self.side_email.setVisible(bool(email))
        self.side_detail.setText(detail)

    def sign_out(self) -> None:
        also = (" and clear the Notion login in the sign-in window"
                if self.prefs.clear_browser_on_sign_out else "")
        if QMessageBox.question(self, "Sign out", f"Sign out, forget the saved sign-in{also}?") \
                != QMessageBox.StandardButton.Yes:
            return
        auth.clear()
        if self.prefs.clear_browser_on_sign_out:
            clear_browser_session()
        self._reset_view()
        self.source = None
        self.creds = None
        self.account_name = ""
        self.notion_photo = None
        self.user_label.setText("Not signed in")
        self._show_account("", "")
        self._set_signed_in(False)

    def _clear_feed(self) -> None:
        """Back to the empty start page: no feed, no table, no preview, no filters."""
        if self.editing:
            self._leave_editor(force=True)
        self.feed_permission = None
        self._permission_feed_id = None
        self.card_delegate.feed = None
        self.feed = None
        self.loading_bodies.clear()
        self.model.set_feed(None)
        self.filter_panel.set_feed(None, [])
        self.filters_btn.setChecked(False)
        self.filter_edit.clear()
        self.url_edit.clear()
        self.hover.hide()
        self.feed_title.setText(f"<h2>{START_TITLE}</h2>")
        self.preview.setHtml(_start_html())
        self.count_label.setText("")

    def housekeeping(self) -> None:
        """Before closing: clear the feed on screen. The next start opens on the empty start page,
        unless "Reopen what I was viewing last time" is ticked."""
        if self.prefs.reopen_last_feed and self.feed and self.feed.url:
            self.settings.setValue("last_source", self.feed.url)
        elif not self.prefs.reopen_last_feed:
            self.settings.remove("last_source")  # also left behind by versions that always reopened it
        self._clear_feed()

    def _reset_view(self) -> None:
        """Forget everything loaded through the current account."""
        self._clear_feed()
        self.page_previews.clear()
        self.tree.clear()
        self.guest_tree.clear()
        self.workspace_nodes = {}
        if self.changelog_task:
            self.changelog_task.cancel()
            self.changelog_task = None
        if self.offline_task:
            self.offline_task.cancel()
            self.offline_task = None

    def _set_signed_in(self, on: bool) -> None:
        self.act_login.setEnabled(not on)
        self.act_logout.setEnabled(on)
        self.act_refresh.setEnabled(on)
        self.act_reload.setEnabled(on)
        self.act_export.setEnabled(on)
        self.act_save_offline.setEnabled(on)
        self.export_btn.setEnabled(on)

    def _on_error(self, what: str):
        def handler(exc: Exception) -> None:
            self.statusBar().clearMessage()
            if isinstance(exc, AuthError):
                QMessageBox.information(self, "Session expired", f"{exc}")
                auth.clear()
                self._set_signed_in(False)
                self.sign_in()
                return
            box = QMessageBox(QMessageBox.Icon.Warning, what, str(exc), parent=self)
            details = getattr(exc, "traceback_text", "")
            if details:
                box.setDetailedText(details)
            box.exec()
        return handler

    # ------------------------------------------------------------- workspaces
    def refresh_workspaces(self) -> None:
        if not self.source:
            return
        if self.offline:
            self.source.go_online()  # Refresh is also "try to reconnect"
        self.hover.hide()
        self.page_previews.clear()
        for tree in (self.guest_tree, self.tree):
            tree.clear()
            tree.addTopLevelItem(self._note_item("Loading…"))

        def ok(nodes: list[TreeNode]) -> None:
            self.workspace_nodes = {n.id: n for n in nodes if n.kind == "workspace"}
            self._update_recent_workspaces()
            guests = [n for n in nodes if n.is_guest]
            members = [n for n in nodes if not n.is_guest]

            # Guest workspaces: opened straight away to show what was shared with you.
            self.guest_tree.clear()
            for node in guests:
                item = self._tree_item(node)
                self.guest_tree.addTopLevelItem(item)
                item.setExpanded(True)
            if not guests:
                self.guest_tree.addTopLevelItem(self._note_item("You are not a guest in any workspace."))

            self.tree.clear()
            for node in members:
                self.tree.addTopLevelItem(self._tree_item(node))
            if len(members) == 1:
                self.tree.topLevelItem(0).setExpanded(True)
            if not members:
                self.tree.addTopLevelItem(self._note_item(
                    "None of your own — see Guest workspaces." if guests
                    else "No workspaces — paste a page link above."))
            self._show_connection()
            if self.offline:
                self.statusBar().showMessage("Offline: showing the workspaces saved on this computer. "
                                             "Press F5 to try again.", 10000)
            self._record_changes(list(self.workspace_nodes.values()))

        def fail(exc: Exception) -> None:
            for tree in (self.guest_tree, self.tree):
                tree.clear()
                tree.addTopLevelItem(self._note_item("Could not list workspaces — paste a page link above."))
            self._on_error("Could not list workspaces")(exc)

        self.runner.run(self.source.list_workspaces, on_done=ok, on_failed=fail)

    @staticmethod
    def _note_item(text: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem([text])
        item.setDisabled(True)
        return item

    def _tree_item(self, node: TreeNode) -> QTreeWidgetItem:
        icon = node.icon or {"workspace": "🏢", "teamspace": "👥", "page": "📄", "database": "🗃️"}.get(node.kind, "")
        label = f"{icon} {node.title}".strip()
        if node.is_guest:
            label += "  (guest)"
        item = QTreeWidgetItem([label])
        item.setData(0, NODE_ROLE, node)
        if node.has_children:
            placeholder = QTreeWidgetItem(["Loading…"])
            placeholder.setData(0, NODE_ROLE, PLACEHOLDER)
            item.addChild(placeholder)
        return item

    def _on_tree_expanded(self, item: QTreeWidgetItem) -> None:
        if item.childCount() != 1 or item.child(0).data(0, NODE_ROLE) != PLACEHOLDER:
            return
        node: TreeNode = item.data(0, NODE_ROLE)
        item.child(0).setData(0, NODE_ROLE, "__loading__")

        def ok(children: list[TreeNode]) -> None:
            item.takeChildren()
            for child in children:
                item.addChild(self._tree_item(child))
            if not children:
                empty = QTreeWidgetItem(["(no sub-pages)"])
                empty.setDisabled(True)
                item.addChild(empty)

        def fail(exc: Exception) -> None:
            item.takeChildren()
            err = QTreeWidgetItem([f"(could not load: {exc})"])
            err.setDisabled(True)
            item.addChild(err)

        self.runner.run(self.source.list_children, node, on_done=ok, on_failed=fail)

    def _on_tree_activated(self, item: QTreeWidgetItem) -> None:
        node = item.data(0, NODE_ROLE)
        if isinstance(node, TreeNode) and node.kind in ("page", "database"):
            self.load_feed(node.id)

    def _tree_menu(self, pos, tree: Optional[QTreeWidget] = None) -> None:
        tree = tree or self.tree
        item = tree.itemAt(pos)
        node = item.data(0, NODE_ROLE) if item else None
        if not self.act_refresh.isEnabled():
            return
        menu = QMenu(self)
        if isinstance(node, TreeNode):
            tree.setCurrentItem(item)
            if node.kind in ("page", "database"):
                menu.addAction("Load into the table", lambda: self.load_feed(node.id))
                menu.addAction("Open in Notion", lambda: QDesktopServices.openUrl(QUrl(page_url(node.id))))
                menu.addAction("Copy title", lambda: self._copy(node.title, "Title"))
                menu.addAction("Copy link", lambda: self._copy(page_url(node.id)))
                menu.addSeparator()
            if node.has_children:
                menu.addAction(icons.icon("refresh", self.theme_manager.theme.text), feed_view.refresh_label(node),
                               lambda: self.refresh_tree_item(item))
        menu.addAction(self.act_refresh)
        menu.exec(tree.viewport().mapToGlobal(pos))

    def refresh_tree_item(self, item: QTreeWidgetItem) -> None:
        """Load one workspace, teamspace or page's contents again, without reloading every workspace."""
        node = item.data(0, NODE_ROLE)
        if not isinstance(node, TreeNode) or not node.has_children or not self.source:
            return
        self.hover.hide()
        self.page_previews.clear()
        item.takeChildren()
        placeholder = QTreeWidgetItem(["Loading…"])
        placeholder.setData(0, NODE_ROLE, PLACEHOLDER)
        item.addChild(placeholder)
        if item.isExpanded():
            self._on_tree_expanded(item)
        else:
            item.setExpanded(True)  # loads it through itemExpanded
        self.statusBar().showMessage(f"Refreshing {node.title}…", 3000)

    def _copy(self, text: str, what: str = "Link") -> None:
        QGuiApplication.clipboard().setText(text)
        self.statusBar().showMessage(f"{what} copied.", 3000)

    # ------------------------------------------------------------- table menu
    def _selected_entries(self) -> list[Entry]:
        rows = self.table.selectionModel().selectedRows()
        return [self.proxy.data(r, ENTRY_ROLE) for r in rows]

    def _row_text(self, entry: Entry) -> str:
        """A table row as tab-separated text (pastes into Excel as cells)."""
        cols = feed_view.columns(self.feed)
        md = self.act_markdown.isChecked()
        return "\t".join(feed_view.cell_display(self.feed, entry, c, md) for c in range(len(cols)))

    def _copy_rows(self, entries: Optional[list[Entry]] = None) -> None:
        entries = entries if entries is not None else self._selected_entries()
        if not entries or not self.feed:
            return
        rows = [self._row_text(e) for e in entries]
        if len(rows) == 1:
            self._copy(rows[0], "Row")
        else:
            self._copy("\n".join(["\t".join(feed_view.columns(self.feed))] + rows), f"{len(rows)} rows")

    def _table_menu(self, pos) -> None:
        index = self.table.indexAt(pos)
        entry = self.proxy.data(index.siblingAtColumn(0), ENTRY_ROLE) if index.isValid() else None
        menu = QMenu(self)
        if entry:
            self.table.selectRow(index.row())
            menu.addAction("Copy title", lambda: self._copy(entry.title, "Title"))
            menu.addAction("Copy row", lambda: self._copy_rows([entry])).setShortcut(QKeySequence.StandardKey.Copy)
            menu.addAction("Copy link", lambda: self._copy(entry.url)).setEnabled(bool(entry.url))
            menu.addAction("Open in Notion", lambda: QDesktopServices.openUrl(QUrl(entry.url))).setEnabled(bool(entry.url))
            menu.addSeparator()
            ticked = entry.id in self.model.checked
            menu.addAction("Untick" if ticked else "Tick", lambda: self.model.set_checked([entry], not ticked))
            menu.addSeparator()
            menu.addActions([self.act_edit_note, self.act_duplicate, self.act_set_field, self.act_delete])
        visible = self.proxy.visible_entries()
        if visible:
            menu.addAction("Tick all shown", lambda: self.model.set_checked(visible, True))
            menu.addAction("Untick all", lambda: self.model.set_checked(self.model.entries, False))
            menu.addAction("Copy all shown rows", lambda: self._copy_rows(visible))
        if not menu.isEmpty():
            menu.exec(self.table.viewport().mapToGlobal(pos))

    # ------------------------------------------------------------------ feeds
    def load_from_url(self) -> None:
        text = self.url_edit.text().strip()
        target = extract_id(text)
        if not target:
            QMessageBox.information(self, "Not a Notion link",
                                    "Paste a link to a Notion page or database (or its 32-character id).")
            return
        self.load_feed(target)

    def reload_feed(self) -> None:
        if self.feed:
            self.load_feed(self.feed.id)

    def load_feed(self, target_id: str) -> None:
        if not self.source:
            self.sign_in()
            return
        self.statusBar().showMessage("Loading…")
        self.feed_title.setText("<h2>Loading…</h2>")

        def ok(feed: Feed) -> None:
            self.feed = feed
            self.loading_bodies.clear()
            self.model.set_feed(feed)
            saved = json.loads(self.settings.value(f"filters/{feed.id}", "[]") or "[]")
            self.filter_panel.set_feed(feed, filters_from_json(feed, saved))
            if self.filter_panel.rows:
                self.filters_btn.setChecked(True)
            self.table.sortByColumn(self.model.default_sort_column(), Qt.SortOrder.DescendingOrder)
            self.table.resizeColumnsToContents()
            for col in range(self.model.columnCount()):
                if self.table.columnWidth(col) > 360:
                    self.table.setColumnWidth(col, 360)
            self._render_feed_title()
            self.preview.setHtml("<p style='color:#888'>Select a note to preview it.</p>")
            self._update_counts()
            self._record_feed(feed)
            self._show_connection()
            if feed.saved_at:
                self.statusBar().showMessage(f"Offline: showing the copy of {len(feed.entries)} note(s) saved on "
                                             f"{_saved_when(feed.saved_at)}.", 10000)
            else:
                self.statusBar().showMessage(f"Loaded {len(feed.entries)} note(s).", 5000)
                if self.prefs.offline_enabled and self.prefs.offline_contents:
                    self.save_for_offline(quiet=True)
            self._remember_recent(feed)
            self.card_delegate.feed = feed
            self._check_permission(feed)
            if self.manage_dialog:
                if feed.kind == "database":
                    self.manage_dialog.set_feed(feed)
                else:
                    self.manage_dialog.close()
            target = self.select_after_load.replace("-", "")
            self.select_after_load = ""
            rows = [r for r in range(self.proxy.rowCount())
                    if target and self.proxy.data(self.proxy.index(r, 0), ENTRY_ROLE).id.replace("-", "") == target]
            if rows or self.proxy.rowCount():
                self.table.selectRow(rows[0] if rows else 0)

        def fail(exc: Exception) -> None:
            self.feed_title.setText(f"<h2>{START_TITLE}</h2>" if not self.feed else
                                    f"<h2>{_esc(self.feed.title)}</h2>")
            self._on_error("Could not load")(exc)

        self.runner.run(self.source.load_feed, target_id, on_done=ok, on_failed=fail)

    def _on_filter(self, _text: str = "") -> None:
        self._apply_filters()

    def _apply_filters(self) -> None:
        filters = self.filter_panel.filters()
        self.proxy.set_filters(self.filter_edit.text(), filters)
        active = self.filter_panel.active_count()
        self.filters_btn.setText(f"Filters ({active})" if active else "Filters")
        if self.feed:
            self.settings.setValue(f"filters/{self.feed.id}", json.dumps(filters_to_json(filters)))
        self._update_counts()

    def _on_filters_toggled(self, on: bool) -> None:
        self.filter_panel.setVisible(on)
        if on and self.feed and not self.filter_panel.rows:
            self.filter_panel.add_filter()

    def _update_counts(self) -> None:
        total = len(self.model.entries)
        shown = self.proxy.rowCount()
        ticked = len(self.model.checked)
        self.count_label.setText(f"{shown} of {total} shown · {ticked} ticked")
        if hasattr(self, "access_label"):
            self._update_note_buttons()  # Delete / Set a field act on the ticked notes

    def _current_entry(self) -> Optional[Entry]:
        rows = self.table.selectionModel().selectedRows()
        return self.proxy.data(rows[0], ENTRY_ROLE) if rows else None

    def _on_selection(self, _selected: QItemSelection = None, _deselected: QItemSelection = None) -> None:
        entry = self._current_entry()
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
                    self.statusBar().clearMessage()
                    self.edit_note()
            if self.copy_when_loaded == e.id:
                self.copy_when_loaded = ""
                self.statusBar().clearMessage()
                self.duplicate_note(e)
            self.cards.doItemsLayout()  # a card's snippet (and so its height) may come from the page content
            self.hover.refresh(("entry", e.id))

        def fail(exc: Exception, e=entry) -> None:
            self.loading_bodies.discard(id(e))
            if isinstance(exc, AuthError):
                self._on_error("Could not load page")(exc)
            elif self._current_entry() is e:
                self.preview.setHtml(f"<p style='color:#b00'>Could not load this page: {_esc(str(exc))}</p>")

        self.runner.run(self.source.load_body, entry, on_done=ok, on_failed=fail)

    def _show_entry(self, entry: Entry) -> None:
        order = self.feed.property_names if self.feed else None
        shown = display_entry(entry, self.act_markdown.isChecked())
        self.preview.setHtml(entry_to_html_fragment(shown, order, self.act_markdown.isChecked()))

    # ----------------------------------------------------------------- hover
    def _hover_key(self, view, index):
        if not index.isValid():
            return None
        if view is self.table:
            entry = self.proxy.data(index.siblingAtColumn(0), ENTRY_ROLE)
            return ("entry", entry.id) if entry else None
        item = view.itemFromIndex(index)  # Workspaces or Guest workspaces tree
        node = item.data(0, NODE_ROLE) if item else None
        if isinstance(node, TreeNode):
            self.hover_nodes[node.id] = node
            return ("node", node.id)
        return None

    def _hover_html(self, key) -> str:
        kind, ident = key
        if kind == "entry":
            entry = next((e for e in self.model.entries if e.id == ident), None)
            if not entry:
                return ""
            self._ensure_body(entry)
            shown = display_entry(entry, self.act_markdown.isChecked(), HOVER_MAX_BLOCKS)
            return entry_to_html_fragment(shown, self.feed.property_names if self.feed else None,
                                          self.act_markdown.isChecked())

        node = self.hover_nodes.get(ident)
        if not node:
            return ""
        title = _esc(node.title)
        if node.kind in ("workspace", "teamspace"):
            what = ("Guest workspace: you can see the pages shared with you."
                    if node.is_guest else node.kind.capitalize())
            return f"<h2>{_esc(node.icon or '🏢')} {title}</h2><p>{what}</p><p style='color:#888'>Expand it to browse.</p>"
        if node.kind == "database":
            return (f"<h2>🗃️ {title}</h2><p>Database. Double-click to load it into the table.</p>"
                    f"<p><a href='{page_url(node.id)}'>Open in Notion</a></p>")
        if node.id not in self.page_previews:
            self._load_page_preview(node)
        page = Entry(id=node.id, title=node.title, url=page_url(node.id), blocks=self.page_previews.get(node.id))
        hint = "<p style='color:#888'><i>Double-click to load this page as a feed.</i></p>"
        md = self.act_markdown.isChecked()
        return entry_to_html_fragment(display_entry(page, md, HOVER_MAX_BLOCKS), None, md) + hint

    def _load_page_preview(self, node: TreeNode) -> None:
        if not self.source or node.id in self.loading_bodies:
            return
        self.loading_bodies.add(node.id)
        stub = Entry(id=node.id, title=node.title, url=page_url(node.id))

        def ok(blocks) -> None:
            self.loading_bodies.discard(node.id)
            self.page_previews[node.id] = blocks
            self.hover.refresh(("node", node.id))

        def fail(exc: Exception) -> None:
            self.loading_bodies.discard(node.id)
            self.page_previews[node.id] = [Block(type="paragraph", rich_text=[
                RichText(f"Could not load this page: {exc}", italic=True)])]
            self.hover.refresh(("node", node.id))

        self.runner.run(self.source.load_body, stub, on_done=ok, on_failed=fail)

    def _on_markdown_toggled(self, on: bool) -> None:
        self.settings.setValue("interpret_markdown", on)
        self.prefs.interpret_markdown = on
        if hasattr(self, "model"):
            selected = self._current_entry()
            self.model.set_interpret_markdown(on)
            if selected:
                rows = [r for r in range(self.proxy.rowCount())
                        if self.proxy.data(self.proxy.index(r, 0), ENTRY_ROLE) is selected]
                if rows:
                    self.table.selectRow(rows[0])
        entry = self._current_entry()
        if entry:
            self._show_entry(entry)

    def set_theme(self, key: str) -> None:
        self.settings.setValue("theme", key)
        self.prefs.theme = key
        if key in self.theme_actions:
            self.theme_actions[key].setChecked(True)
        self.theme_manager.set_key(key)

    def _render_feed_title(self) -> None:
        """Feed title with its link; the link colour is fixed when the label text is set."""
        if not self.feed:
            return
        link = self.theme_manager.theme.link
        saved = (f' <span style="font-size:small; color:{self.theme_manager.theme.muted}">'
                 f'(saved copy, {_saved_when(self.feed.saved_at)})</span>' if self.feed.saved_at else "")
        self.feed_title.setText(f'<h2>{_esc(self.feed.title)}{saved} <a href="{self.feed.url}" '
                                f'style="font-size:small; color:{link}">open in Notion</a></h2>')

    def _on_theme_changed(self, theme) -> None:
        self.sidebar.setPalette(sidebar_palette(theme))
        self.sidebar_btn.setIcon(icons.icon("sidebar", theme.muted))
        for btn in (self.guest_refresh_btn, self.refresh_btn):
            btn.setIcon(icons.icon("refresh", theme.side_muted, disabled=theme.side_input))
        self.reload_btn.setIcon(icons.icon("refresh", theme.muted, disabled=theme.border))
        self.card_delegate.theme = theme
        self.cards.viewport().update()
        self._render_feed_title()
        css = preview_css(theme, self.prefs.preview_font_size)
        self.preview.document().setDefaultStyleSheet(css)
        self.hover.popup.set_css(css)
        entry = self._current_entry()
        if entry:
            self._show_entry(entry)
        else:
            self.preview.setHtml(self.preview.toHtml())
        if self.hover.popup.isVisible() and self.hover.popup.key:
            self.hover.refresh(self.hover.popup.key)

    def _on_hover_toggled(self, on: bool) -> None:
        self.settings.setValue("hover_preview", on)
        self.prefs.hover_preview = on
        if hasattr(self, "hover"):
            self.hover.enabled = on
            if not on:
                self.hover.hide()

    def _open_selected_in_notion(self) -> None:
        entry = self._current_entry()
        if entry and entry.url:
            QDesktopServices.openUrl(QUrl(entry.url))

    # ----------------------------------------------------------------- export
    def export(self) -> None:
        if not self.feed or not self.model.entries:
            QMessageBox.information(self, "Nothing to export", "Load a page or database first.")
            return
        visible = self.proxy.visible_entries()
        checked_visible = [e for e in visible if e.id in self.model.checked]
        shown_ids = {e.id for e in visible}
        checked_hidden = [e for e in self.model.entries if e.id in self.model.checked and e.id not in shown_ids]
        checked = checked_visible + checked_hidden

        dialog = ExportDialog(len(checked), len(visible), self.export_options, self)
        if dialog.exec() != ExportDialog.DialogCode.Accepted:
            return
        opts = dialog.options()
        self.export_options = opts
        self.settings.setValue("export_options", json.dumps(asdict(opts)))
        self.prefs.export_options = opts
        entries = checked if opts.checked_only else visible
        if not entries:
            QMessageBox.information(self, "Nothing to export", "No notes match the selection.")
            return

        ext = FORMATS[opts.fmt]
        start_dir = self.settings.value("export_dir", "") or str(Path.home() / "Documents")
        if opts.per_entry:
            folder = QFileDialog.getExistingDirectory(self, "Choose a folder for the exported files", start_dir)
            if not folder:
                return
            target = Path(folder) / safe_filename(self.feed.title)
            self.settings.setValue("export_dir", folder)
        else:
            suggested = str(Path(start_dir) / (safe_filename(self.feed.title) + ext))
            filt = {"markdown": "Markdown (*.md)", "html": "HTML (*.html *.htm)",
                    "docx": "Word document (*.docx)"}[opts.fmt]
            path, _ = QFileDialog.getSaveFileName(self, "Export notes", suggested, filt)
            if not path:
                return
            target = Path(path)
            self.settings.setValue("export_dir", str(target.parent))

        dlg = QProgressDialog("Preparing export…", "Cancel", 0, 0, self)
        dlg.setWindowTitle("Exporting")
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.setMinimumDuration(0)
        task = Task(run_export, self.source, self.feed, entries, opts, target, report_progress=True)
        dlg.canceled.connect(task.cancel)

        def on_progress(done: int, total: int, text: str) -> None:
            dlg.setMaximum(max(total, 1))
            dlg.setValue(done)
            dlg.setLabelText(text)

        def ok(paths) -> None:
            dlg.reset()
            dlg.deleteLater()
            if paths is None:
                self.statusBar().showMessage("Export cancelled.", 5000)
                return
            first = paths[0]
            self.statusBar().showMessage(f"Exported {len(entries)} note(s) to {first}", 10000)
            box = QMessageBox(QMessageBox.Icon.Information, "Export complete",
                              f"Exported {len(entries)} note(s).\n\n{first}", parent=self)
            open_btn = box.addButton("Open", QMessageBox.ButtonRole.AcceptRole)
            folder_btn = box.addButton("Show folder", QMessageBox.ButtonRole.ActionRole)
            box.addButton(QMessageBox.StandardButton.Close)
            box.exec()
            if box.clickedButton() is open_btn:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(first)))
            elif box.clickedButton() is folder_btn:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(first.parent)))
            if self._current_entry():
                self._show_entry(self._current_entry())

        def fail(exc: Exception) -> None:
            dlg.reset()
            dlg.deleteLater()
            self._on_error("Export failed")(exc)

        self.runner.start(task, ok, fail, on_progress)

    # --------------------------------------------------------------- settings
    def _qget(self, key: str):
        return self.settings.value(key, None)

    def _qput(self, key: str, value) -> None:
        self.settings.setValue(key, json.dumps(value) if isinstance(value, dict) else value)

    def open_settings(self, tab: str = "") -> None:
        dialog = SettingsDialog(Preferences.load(self._qget), self,
                                clear_recent=self._clear_recent, clear_filters=self._clear_filters,
                                open_data_folder=lambda: QDesktopServices.openUrl(
                                    QUrl.fromLocalFile(str(log_dir()))),
                                account_status=self._account_status, is_signed_in=lambda: self.creds is not None,
                                sign_in=self.sign_in, sign_out=self.sign_out,
                                view_change_logs=self.open_change_logs,
                                offline_info=self._offline_info, clear_offline=self.offline_store.clear,
                                check_updates=lambda: self.updater.check(True))
        if tab:
            names = [dialog.tabs.tabText(i) for i in range(dialog.tabs.count())]
            if tab in names:
                dialog.tabs.setCurrentIndex(names.index(tab))
        dialog.applied.connect(self.apply_preferences)
        dialog.exec()
        dialog.deleteLater()

    def _account_status(self) -> list[str]:
        saved = (auth.load() is not None) if self.creds else None
        return auth.describe(self.creds, getattr(self, "account_name", ""), saved)

    def _save_prefs(self, prefs: Preferences) -> None:
        """Store settings changed outside the Settings window (e.g. when updates were last checked)."""
        prefs.save(self._qput)
        self.prefs = prefs

    def apply_preferences(self, prefs: Preferences) -> None:
        """Save the settings and apply them to the running window."""
        prefs.save(self._qput)
        self.prefs = prefs
        # Keep me signed in: remove or (re)store the saved sign-in to match.
        if not prefs.remember_sign_in:
            auth.clear()
        elif self.creds and auth.load() is None:
            auth.save(self.creds)
        self.export_options = prefs.export_options
        if isinstance(self.source, CachedSource):
            self.source.save = prefs.offline_enabled
        self.hover.set_delay(prefs.hover_delay_ms)
        self.recent.set_limit(prefs.recent_limit)
        self._save_recent()
        if self.act_hover.isChecked() != prefs.hover_preview:
            self.act_hover.setChecked(prefs.hover_preview)
        if self.act_markdown.isChecked() != prefs.interpret_markdown:
            self.act_markdown.setChecked(prefs.interpret_markdown)
        if prefs.theme != self.theme_manager.key:
            self.set_theme(prefs.theme)
        else:
            self._on_theme_changed(self.theme_manager.theme)  # text size may have changed
        if self.changelog_dialog:
            self.changelog_dialog.set_folder(prefs.changelog_folder)
        self._show_account(self.account_name, self.side_detail.text())  # the profile picture may have changed
        self.statusBar().showMessage("Settings saved.", 3000)

    # ------------------------------------------------------------- change log
    def _snapshots(self) -> changelog.SnapshotStore:
        return changelog.snapshot_store(log_dir(), self.account_name)

    def _record_changes(self, workspaces: list[TreeNode]) -> None:
        """After a refresh: compare every workspace with the last refresh and write change logs."""
        if not (self.prefs.changelog_enabled and self.source and workspaces) or self.changelog_task \
                or self.offline:  # saved copies cannot tell what changed in Notion
            return
        source = changelog.LockedSource(self.source, SOURCE_LOCK)

        def current() -> bool:  # ignore results of a check that was cancelled (sign-out, account switch)
            return self.changelog_task is task

        def ok(paths) -> None:
            if not current():
                return
            self.changelog_task = None
            if paths:
                self.statusBar().showMessage(f"Change log: {len(paths)} log(s) written — View → Change logs "
                                             "(Ctrl+L).", 10000)
                if self.changelog_dialog:
                    self.changelog_dialog.reload()
            else:
                self.statusBar().showMessage("Change log: no changes since the last refresh.", 5000)

        def fail(exc: Exception) -> None:
            if not current():
                return
            self.changelog_task = None
            log_exception(type(exc), exc, exc.__traceback__)
            self.statusBar().showMessage(f"Could not write the change log: {exc}", 10000)

        def progress(_done: int, _total: int, text: str) -> None:
            if text and current():
                self.statusBar().showMessage(text)

        task = Task(changelog.record, source, workspaces, self._snapshots(), self.prefs.changelog_folder,
                    include_rows=self.prefs.changelog_rows, always=self.prefs.changelog_always,
                    checked_by=self.account_name,
                    include_content=self.prefs.changelog_rows and self.prefs.changelog_contents,
                    report_progress=True, lock=None)
        self.changelog_task = self.runner.start(task, ok, fail, progress)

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
                self.statusBar().showMessage(f"Change log written for {feed.title} — View → Change logs (Ctrl+L).",
                                             8000)
                if self.changelog_dialog:
                    self.changelog_dialog.reload()

        def fail(exc: Exception) -> None:  # e.g. the log folder is not writable
            log_exception(type(exc), exc, exc.__traceback__)
            self.statusBar().showMessage(f"Could not write the change log: {exc}", 10000)

        task = Task(changelog.record_feed, feed, label, self._snapshots(), self.prefs.changelog_folder,
                    always=self.prefs.changelog_always, checked_by=self.account_name, source=source,
                    lock=self.feedlog_lock)
        self.runner.start(task, ok, fail)

    def open_change_logs(self) -> None:
        if self.changelog_dialog is None:
            ws = self.workspace_nodes.get(self.feed.workspace_id) if self.feed else None
            self.changelog_dialog = ChangeLogDialog(
                self.prefs.changelog_folder, self, workspace=changelog.workspace_label(ws) if ws else "",
                open_settings=lambda: self.open_settings("Change log"))
            self.changelog_dialog.finished.connect(self._change_logs_closed)
        else:
            self.changelog_dialog.reload()
        self.changelog_dialog.show()
        self.changelog_dialog.raise_()
        self.changelog_dialog.activateWindow()

    def _change_logs_closed(self, _result: int = 0) -> None:
        if self.changelog_dialog:
            self.changelog_dialog.deleteLater()
            self.changelog_dialog = None

    # ------------------------------------------------------------------ notes
    def _check_permission(self, feed: Feed) -> None:
        """Ask Notion (in the background) whether this account may add and edit notes in ``feed``."""
        if getattr(self, "_permission_feed_id", None) != feed.id:  # same database reloaded: keep it meanwhile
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
        return self.note_stack.currentWidget() is self.editor

    def _update_note_buttons(self) -> None:
        perm = self.feed_permission
        can = bool(self.feed and perm and perm.can_write and not self.offline and not self.editing)
        entry = self._current_entry()
        self.new_note_btn.setEnabled(can)
        self.act_new_note.setEnabled(can)
        self.edit_btn.setEnabled(can and entry is not None)
        self.act_edit_note.setEnabled(can and entry is not None)
        manage = self._manage_reason() == ""
        targets = self._targets()
        self.act_manage.setEnabled(bool(self.feed) and not self.editing)
        self.act_duplicate.setEnabled(manage and entry is not None)
        self.act_delete.setEnabled(manage and bool(targets))
        self.act_set_field.setEnabled(manage and bool(targets))
        self.act_delete.setText(f"Delete {notes_word(len(targets))}…" if len(targets) > 1 else "Delete note…")
        self.act_set_field.setText(f"Set a field on {notes_word(len(targets))}…" if len(targets) > 1
                                   else "Set a field…")
        if self.manage_dialog:
            self.manage_dialog.refresh_access()
        reason = perm.reason if perm and not perm.can_write else ""
        self.access_label.setText("🔒 Read only" if reason else "")
        self.access_label.setToolTip(reason)
        for w in (self.new_note_btn, self.edit_btn):
            w.setToolTip(reason or w.toolTip())

    def new_note(self) -> None:
        if not (self.feed and self.feed_permission and self.feed_permission.can_write) or self.editing:
            if self.feed_permission and self.feed_permission.reason:
                self.statusBar().showMessage(self.feed_permission.reason, 10000)
            return
        self.editor.start_new(self.feed)
        self._enter_editor()

    def edit_note(self) -> None:
        entry = self._current_entry()
        if not (entry and self.feed and self.feed_permission and self.feed_permission.can_write) or self.editing:
            return
        if not entry.body_loaded:  # open the editor once the page content is here
            self.edit_when_loaded = entry.id
            self.statusBar().showMessage("Loading the note's page content…")
            self._ensure_body(entry)
            return
        self.editor.start_edit(self.feed, entry)
        self._enter_editor()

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
        ticked = [e for e in self.model.entries if e.id in self.model.checked]
        entry = self._current_entry()
        return ticked or ([entry] if entry else [])

    def _can_manage(self) -> bool:
        reason = self._manage_reason()
        if reason:
            self.statusBar().showMessage(reason, 10000)
        return not reason

    def duplicate_note(self, entry: Optional[Entry] = None) -> None:
        """Open a copy of a note in the editor, as a new note (saved to Notion when you press Save)."""
        entry = entry or self._current_entry()
        if not (entry and self.feed and self._can_manage()):
            return
        if not entry.body_loaded:  # copy the page content too: wait for it
            self.copy_when_loaded = entry.id
            self.statusBar().showMessage("Loading the note's page content…")
            self._ensure_body(entry)
            return
        self.editor.start_copy(self.feed, entry)
        self._enter_editor()

    def delete_notes(self, entries: Optional[list[Entry]] = None) -> None:
        """Move notes to Notion's Trash, after asking."""
        entries = entries if entries is not None else self._targets()
        feed, source = self.feed, self.source
        if not (entries and feed and source and self._can_manage()) or not self._confirm_delete(entries):
            return

        def ok(count) -> None:
            self.model.set_checked(entries, False)
            self.statusBar().showMessage(f"Moved {notes_word(count)} to Notion's Trash.", 8000)
            self.load_feed(feed.id)

        self.statusBar().showMessage(f"Deleting {notes_word(len(entries))}…")
        self.runner.run(source.delete_notes, feed, entries, on_done=ok,
                        on_failed=self._on_error("Could not delete the notes"))

    def _confirm_delete(self, entries: list[Entry]) -> bool:
        box = QMessageBox(QMessageBox.Icon.Question, "Delete notes", delete_question(entries), parent=self)
        delete = box.addButton(f"Delete {notes_word(len(entries))}", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        return box.clickedButton() is delete

    def set_field_on(self, entries: Optional[list[Entry]] = None) -> None:
        """Give one field the same value on several notes (asks which field and value)."""
        entries = entries if entries is not None else self._targets()
        feed, source = self.feed, self.source
        if not (entries and feed and source and self._can_manage()):
            return
        dialog = SetFieldDialog(feed, len(entries), self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        name, value = dialog.value()
        dialog.deleteLater()
        if not accepted:
            return

        def ok(count) -> None:
            shown = f"“{value}”" if value else "empty"
            self.statusBar().showMessage(f"Set {name} to {shown} on {notes_word(count)}.", 8000)
            self.select_after_load = entries[0].id if len(entries) == 1 else ""
            self.load_feed(feed.id)

        self.statusBar().showMessage(f"Saving {name} on {notes_word(len(entries))}…")
        self.runner.run(source.set_field, feed, entries, name, value, on_done=ok,
                        on_failed=self._on_error("Could not change the notes"))

    def open_manage_notes(self) -> None:
        if not self.feed:
            return
        if self.feed.kind != "database":
            QMessageBox.information(self, "Manage notes", can_manage(self.feed, Permission(True)).reason)
            return
        if self.manage_dialog is None:
            self.manage_dialog = ManageNotesDialog(
                self.feed, self, delete=self.delete_notes, duplicate=self.duplicate_note,
                set_field=self.set_field_on, reason=self._manage_reason)
            self.manage_dialog.finished.connect(self._manage_closed)
        self.manage_dialog.show()
        self.manage_dialog.raise_()
        self.manage_dialog.activateWindow()

    def _manage_closed(self, _result: int = 0) -> None:
        if self.manage_dialog:
            self.manage_dialog.deleteLater()
            self.manage_dialog = None

    def _enter_editor(self) -> None:
        self.note_stack.setCurrentWidget(self.editor)
        self.middle.setEnabled(False)  # one note at a time: save or cancel first
        self._update_note_buttons()

    def _confirm_leave_editor(self) -> bool:
        if not self.editing or not self.editor.dirty or not self.isVisible():  # hidden: nobody to ask
            return True
        return QMessageBox.question(self, "Unsaved changes", "Discard the changes to this note?") \
            == QMessageBox.StandardButton.Yes

    def _leave_editor(self, force: bool = False) -> None:
        if not force and not self._confirm_leave_editor():
            return
        self.note_stack.setCurrentIndex(0)
        self.middle.setEnabled(True)
        self.editor.dirty = False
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
            self.statusBar().showMessage(f"Saved “{draft.title.strip()}” to Notion.", 8000)
            self.select_after_load = page_id or (entry.id if entry else "")
            self.load_feed(feed.id)

        def fail(exc: Exception) -> None:
            self.editor.set_busy(False)
            log_exception(type(exc), exc, exc.__traceback__)
            QMessageBox.warning(self, "Could not save the note", str(exc))

        self.runner.run(save, on_done=ok, on_failed=fail)

    def _cards_menu(self, pos) -> None:
        index = self.cards.indexAt(pos)
        entry = self.proxy.data(index, ENTRY_ROLE) if index.isValid() else None
        menu = QMenu(self)
        if entry:
            self.table.selectRow(index.row())
            menu.addAction(self.act_edit_note)
        menu.addAction(self.act_new_note)
        if entry:
            menu.addAction(self.act_duplicate)
            menu.addSeparator()
            menu.addAction(self.act_set_field)
            menu.addAction(self.act_delete)
            menu.addSeparator()
            menu.addAction("Open in Notion", lambda: QDesktopServices.openUrl(QUrl(entry.url))).setEnabled(bool(entry.url))
            menu.addAction("Copy title", lambda: self._copy(entry.title, "Title"))
            menu.addAction("Copy link", lambda: self._copy(entry.url)).setEnabled(bool(entry.url))
        if entry or self.proxy.rowCount():
            menu.addSeparator()
        if entry:
            ticked = entry.id in self.model.checked
            menu.addAction("Untick (not exported)" if ticked else "Tick for export\tSpace",
                           lambda: self.model.set_checked([entry], not ticked))
        if self.proxy.rowCount():
            menu.addAction("Tick all shown", lambda: self.model.set_checked(self.proxy.visible_entries(), True))
            menu.addAction("Untick all", lambda: self.model.set_checked(self.model.entries, False))
        menu.exec(self.cards.viewport().mapToGlobal(pos))

    def _tick_current_card(self) -> None:
        """Space on a card ticks or unticks it, like clicking its tick box."""
        index = self.cards.currentIndex()
        entry = self.proxy.data(index, ENTRY_ROLE) if index.isValid() else None
        if entry:
            self.model.set_checked([entry], entry.id not in self.model.checked)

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
            QMessageBox.information(self, "Save for offline use",
                                    "Offline copies are switched off in Settings → Offline.")
            return
        if self.offline or self.feed.saved_at:
            if not quiet:
                QMessageBox.information(self, "Save for offline use",
                                        "You are offline. Press F5 to reconnect, then try again.")
            return
        feed, source = self.feed, self.source

        def run(progress, cancelled):
            return source.save_for_offline(feed, progress, cancelled, lock=SOURCE_LOCK)

        def on_progress(done: int, total: int, text: str) -> None:
            if text:
                self.statusBar().showMessage(f"Saving for offline use: {done + 1} of {total} — {text}")

        def ok(count) -> None:
            self.offline_task = None
            self.statusBar().showMessage(
                f"Saved the page content of {count} of {len(feed.entries)} note(s) for offline use."
                + (" The connection was lost; the rest can be saved later." if source.offline else ""), 10000)
            self._show_connection()

        def fail(exc: Exception) -> None:
            self.offline_task = None
            self._on_error("Could not save for offline use")(exc)

        self.offline_task = self.runner.start(Task(run, report_progress=True, lock=None), ok, fail, on_progress)

    def open_offline_library(self) -> None:
        account = self.account_name or self.offline_store.get_meta("last_account")
        dialog = OfflineDialog(self.offline_store, account, self,
                               open_feed=self.load_feed if self.source else None)
        dialog.exec()
        dialog.deleteLater()

    def _clear_recent(self) -> None:
        self.recent.clear_unpinned()
        self._save_recent()

    def _clear_filters(self) -> None:
        self.settings.remove("filters")
        self.filter_panel.clear()

    # ----------------------------------------------------------------- recent
    def _saved_recent(self):
        try:
            return json.loads(self.settings.value("recent_sources", "[]") or "[]")
        except ValueError:
            return []

    def _save_recent(self) -> None:
        self.settings.setValue("recent_sources", json.dumps(self.recent.to_json()))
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
        tree.clear()
        if not len(self.recent):
            empty = QTreeWidgetItem(["Pages and databases you open appear here."])
            empty.setDisabled(True)
            tree.addTopLevelItem(empty)
            return
        for group in self.recent.groups():
            ws_label = f"{group.icon} {group.name}" + ("  (guest)" if group.is_guest else "")
            top = QTreeWidgetItem([ws_label, ""])
            top.setData(0, NODE_ROLE, None)
            tree.addTopLevelItem(top)
            for item in group.items:
                icon = "🗃️" if item.kind == "database" else "📄"
                pin = "📌 " if item.pinned else ""
                child = QTreeWidgetItem([f"{pin}{icon} {item.label}", short_time(item.opened_at)])
                child.setData(0, NODE_ROLE, item.url)
                opened = relative_time(item.opened_at)
                tip = f"{item.label}\n{item.workspace or 'Unknown workspace'}\n{item.url}"
                child.setToolTip(0, tip + (f"\nOpened {opened}" if opened else ""))
                child.setToolTip(1, f"Opened {opened}" if opened else "")
                child.setForeground(1, self.palette().placeholderText())
                top.addChild(child)
            top.setExpanded(True)
        # The time column is as wide as its longest time (plus a little room), so it is never cut off;
        # the page names take the rest and are elided instead.
        tree.header().setStretchLastSection(False)
        tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        fm = tree.fontMetrics()
        times = [top_item.child(i).text(1) for t in range(tree.topLevelItemCount())
                 for top_item in [tree.topLevelItem(t)] for i in range(top_item.childCount())]
        tree.setColumnWidth(1, max((fm.horizontalAdvance(x) for x in times), default=0) + fm.averageCharWidth() * 2)

    def _recent_url(self, item: Optional[QTreeWidgetItem]) -> str:
        return item.data(0, NODE_ROLE) or "" if item else ""

    def _on_recent_activated(self, item: QTreeWidgetItem) -> None:
        url = self._recent_url(item)
        if url:
            self.url_edit.setText(url)
            self.load_from_url()

    def _recent_menu(self, pos) -> None:
        item = self.recent_tree.itemAt(pos)
        url = self._recent_url(item)
        menu = QMenu(self)
        if url:
            entry = self.recent.find(url)
            menu.addAction("Open", lambda: self._on_recent_activated(item))
            menu.addAction("Unpin" if entry and entry.pinned else "Pin to top",
                           lambda: (self.recent.toggle_pin(url), self._save_recent()))
            menu.addAction("Open in Notion", lambda: QDesktopServices.openUrl(QUrl(url)))
            menu.addAction("Copy title", lambda: self._copy(entry.label if entry else url, "Title"))
            menu.addAction("Copy link", lambda: self._copy(url))
            menu.addSeparator()
            menu.addAction("Remove from list", lambda: (self.recent.remove(url), self._save_recent()))
        clear = menu.addAction("Clear unpinned", lambda: (self.recent.clear_unpinned(), self._save_recent()))
        clear.setEnabled(any(not i.pinned for i in self.recent))
        menu.exec(self.recent_tree.viewport().mapToGlobal(pos))

    # ----------------------------------------------------------------- layout
    def _set_sidebar_visible(self, on: bool) -> None:
        self.settings.setValue("sidebar_visible", on)
        self.dock.setVisible(on)

    def _show_sidebar_tip(self, on: bool) -> None:
        self.sidebar_btn.setToolTip(("Hide the sidebar" if on else "Show the sidebar") + " (Ctrl+\\)")

    def reset_layout(self) -> None:
        """View > Reset layout: the sidebar shown at its first width, every pane split as on first start,
        and the window back to its first size in the middle of the screen."""
        self.act_sidebar.setChecked(True)
        if self.isMaximized() or self.isFullScreen():
            self.showNormal()
        self.resize(*WINDOW_SIZE)
        screen = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        frame = self.frameGeometry()
        frame.moveCenter(screen.center())
        self.move(frame.topLeft())
        self.resizeDocks([self.dock], [SIDEBAR_WIDTH], Qt.Orientation.Horizontal)
        self.sidebar_split.setSizes(SIDEBAR_SECTION_SIZES)
        self.note_split.setSizes(NOTE_SPLIT_SIZES)
        self.statusBar().showMessage("Layout reset.", 3000)

    def _about(self) -> None:
        dialog = AboutDialog(self, self.account_name, self.settings.fileName(), open_guide=self.open_guide)
        dialog.exec()
        dialog.deleteLater()

    def closeEvent(self, event) -> None:  # noqa: N802
        if not self._confirm_leave_editor():
            event.ignore()
            return
        self.settings.setValue("geometry", self.saveGeometry())
        self.housekeeping()
        if self.offline_task:
            self.offline_task.cancel()
        self.updater.on_close()  # an update waiting to be installed starts installing once the app has closed
        super().closeEvent(event)


def _round_pixmap(data: bytes, size: int, ratio: float = 1.0) -> Optional[QPixmap]:
    """A picture cut to a circle ``size`` pixels across (sharp on high-DPI screens), or None if unreadable."""
    image = QImage.fromData(data)
    if image.isNull():
        return None
    px = max(1, round(size * ratio))
    image = image.scaled(px, px, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                         Qt.TransformationMode.SmoothTransformation)
    x, y = (image.width() - px) // 2, (image.height() - px) // 2
    out = QPixmap(px, px)
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addEllipse(0, 0, px, px)
    painter.setClipPath(path)
    painter.drawImage(0, 0, image, x, y, px, px)
    painter.end()
    out.setDevicePixelRatio(ratio)
    return out


def _saved_when(iso: str) -> str:
    return iso.replace("T", " ")[:16]


def _start_html() -> str:
    return (f"<h3 style='color:#888'>{_esc(START_TITLE)}</h3>"
            f"<p style='color:#888'>{_esc(START_HINT)}</p>")


def _esc(text: str) -> str:
    import html
    return html.escape(text)
