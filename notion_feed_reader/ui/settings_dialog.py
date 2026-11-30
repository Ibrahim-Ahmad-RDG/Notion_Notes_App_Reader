"""Settings dialog (PyQt6 edition): sections listed on the left, each page a title and cards of settings."""
from __future__ import annotations

import html
from dataclasses import replace
from typing import Callable, Optional

from PyQt6.QtCore import QSize, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QSpinBox,
    QTabWidget, QVBoxLayout, QWidget,
)

from notion_feed_reader import __version__, avatar, changelog, images, themes, updates
from notion_feed_reader.export import ExportOptions
from notion_feed_reader.preferences import LIMITS, LOGIN_METHODS, Preferences
from notion_feed_reader.settings_pages import PAGES
from notion_feed_reader.ui import icons, theming
from notion_feed_reader.ui.theme_picker import ThemePicker


class SettingsDialog(QDialog):
    """Edits Preferences. ``applied`` is emitted on Apply and OK."""

    applied = pyqtSignal(object)  # Preferences

    def __init__(self, prefs: Preferences, parent=None, *,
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
                 check_updates: Optional[Callable[[], None]] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setObjectName("settingsDialog")
        self.resize(900, 640)
        self._base = prefs
        self._account_status = account_status or (lambda: ["Not signed in."])
        self._is_signed_in = is_signed_in or (lambda: False)
        self._sign_in, self._sign_out = sign_in, sign_out

        # The pages live in a tab widget without its tab bar; the list on the left picks the page.
        self.tabs = tabs = QTabWidget()
        tabs.tabBar().hide()
        tabs.setDocumentMode(True)
        builders = {
            "General": lambda: self._general_tab(clear_recent, clear_filters, open_data_folder),
            "Account": self._account_tab, "Appearance": self._appearance_tab, "Export": self._export_tab,
            "Change log": lambda: self._changelog_tab(view_change_logs),
            "Offline": lambda: self._offline_tab(offline_info, clear_offline),
            "Updates": lambda: self._updates_tab(check_updates),
        }
        t = theming.current_theme()
        self.nav = QListWidget()
        self.nav.setObjectName("settingsNav")
        self.nav.setIconSize(QSize(16, 16))
        self.nav.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        for name, subtitle, icon_name in PAGES:
            tabs.addTab(self._page(name, subtitle, builders[name]()), name)
            item = QListWidgetItem(icons.icon(icon_name, t.muted, selected=t.accent), name)
            item.setSizeHint(QSize(160, 36))
            self.nav.addItem(item)
        self.nav.currentRowChanged.connect(tabs.setCurrentIndex)
        tabs.currentChanged.connect(self.nav.setCurrentRow)
        self.nav.setCurrentRow(0)
        side = QWidget()
        side.setObjectName("settingsSide")
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        side.setFixedWidth(212)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 18, 12, 12)
        heading = QLabel("Settings")
        heading.setObjectName("settingsHeading")
        sl.addWidget(heading)
        sl.addWidget(self.nav, 1)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(side)
        body.addWidget(tabs, 1)

        footer = QWidget()
        footer.setObjectName("settingsFooter")
        footer.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(16, 10, 16, 10)
        restore = QPushButton("Restore defaults")
        restore.setObjectName("linkButton")
        restore.setCursor(Qt.CursorShape.PointingHandCursor)
        restore.clicked.connect(lambda: self.set_values(Preferences()))
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        apply = QPushButton("Apply")
        apply.clicked.connect(self._apply)
        ok = QPushButton("OK")
        ok.setProperty("primary", True)
        ok.setDefault(True)
        ok.setMinimumWidth(80)
        ok.clicked.connect(self._ok)
        fl.addWidget(restore)
        fl.addStretch(1)
        for b in (cancel, apply, ok):
            fl.addWidget(b)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(body, 1)
        layout.addWidget(footer)
        self.set_values(prefs)

    def _page(self, title: str, subtitle: str, content: QWidget) -> QScrollArea:
        """A settings page: its title, a line saying what it is for, then its cards of settings."""
        page = QWidget()
        page.setObjectName("settingsPage")
        page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(28, 22, 28, 20)
        lay.setSpacing(4)
        head = QLabel(title)
        head.setObjectName("settingsTitle")
        sub = QLabel(subtitle)
        sub.setObjectName("settingsSubtitle")
        sub.setWordWrap(True)
        lay.addWidget(head)
        lay.addWidget(sub)
        lay.addSpacing(10)
        lay.addWidget(content)
        lay.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        for form in content.findChildren(QFormLayout):  # number boxes and lists keep a sensible width
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
            form.setHorizontalSpacing(16)
            form.setVerticalSpacing(10)
        for box in content.findChildren(QSpinBox):
            box.setMinimumWidth(110)
        return scroll

    @staticmethod
    def _card(title: str = "") -> QGroupBox:
        """A rounded card holding related settings (a group box styled by the app's stylesheet)."""
        box = QGroupBox(title)
        box.setObjectName("settingsCard")
        return box

    @staticmethod
    def _hint(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("settingsHint")
        label.setWordWrap(True)
        return label

    # --------------------------------------------------------------- tabs
    def _general_tab(self, clear_recent, clear_filters, open_data_folder) -> QWidget:
        w = QWidget()
        self.reopen = QCheckBox("Reopen what I was viewing last time (otherwise the app starts on an empty page)")
        self.recent_limit = QSpinBox()
        self.recent_limit.setRange(*LIMITS["recent_limit"])
        self.recent_limit.setSuffix(" items")
        start = self._card("Start-up and Recent")
        form = QFormLayout(start)
        form.addRow(self.reopen)
        form.addRow("Recent list keeps", self.recent_limit)
        form.addRow(self._hint("Pinned items are always kept."))

        data = self._card("Saved data")
        dl = QVBoxLayout(data)
        for label, callback, question in (
            ("Clear recent list (keeps pinned items)", clear_recent, "Clear the unpinned items from the Recent list?"),
            ("Clear saved filters", clear_filters, "Remove the filters saved for every database?"),
        ):
            if callback:
                b = QPushButton(label)
                b.clicked.connect(lambda _=False, cb=callback, q=question: self._confirm(q, cb))
                dl.addWidget(b)
        if open_data_folder:
            b = QPushButton("Open app data folder (error log)")
            b.clicked.connect(open_data_folder)
            dl.addWidget(b)

        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(start)
        layout.addWidget(data)
        return w

    def _account_tab(self) -> QWidget:
        w = QWidget()
        account = self._card("Signed in")
        al = QVBoxLayout(account)
        self.account_label = QLabel()
        self.account_label.setWordWrap(True)
        self.account_label.setTextFormat(Qt.TextFormat.RichText)  # "Name <email>" must not turn it into plain text
        self.sign_in_btn = QPushButton("Sign in…")
        self.sign_in_btn.clicked.connect(self._do_sign_in)
        self.sign_out_btn = QPushButton("Sign out")
        self.sign_out_btn.clicked.connect(self._do_sign_out)
        row = QHBoxLayout()
        row.addWidget(self.sign_in_btn)
        row.addWidget(self.sign_out_btn)
        row.addStretch(1)
        al.addWidget(self.account_label)
        al.addLayout(row)

        picture = self._card("Profile picture")
        self.avatar_source = QComboBox()
        for key, label in avatar.SOURCES:
            self.avatar_source.addItem(label, key)
        self.avatar_choose = QPushButton("Choose picture…")
        self.avatar_choose.clicked.connect(self._choose_picture)
        self.avatar_name = QLabel("")
        self.avatar_name.setObjectName("settingsHint")
        self.avatar_source.currentIndexChanged.connect(lambda _i: self._picture_changed())
        prow = QHBoxLayout()
        prow.addWidget(self.avatar_source, 1)
        prow.addWidget(self.avatar_choose)
        pform = QFormLayout(picture)
        pform.addRow("Show in the sidebar", prow)
        pform.addRow("", self.avatar_name)
        pform.addRow(self._hint("Your Notion profile photo is fetched each time you sign in; without one (or "
                                "offline) your initials are shown. A picture you choose is copied into the "
                                "app's data folder."))

        options = self._card("Sign-in options")
        self.remember_sign_in = QCheckBox("Keep me signed in on this computer (Windows Credential Manager)")
        self.auto_sign_in = QCheckBox("Sign in automatically when the app starts")
        self.login_method = QComboBox()
        for key, label in LOGIN_METHODS:
            self.login_method.addItem(label, key)
        self.clear_browser = QCheckBox("Signing out also clears the Notion login in the sign-in window")
        self.remember_sign_in.toggled.connect(self.auto_sign_in.setEnabled)
        form = QFormLayout(options)
        form.addRow(self.remember_sign_in)
        form.addRow(self.auto_sign_in)
        form.addRow("Sign-in window opens on", self.login_method)
        form.addRow(self.clear_browser)
        form.addRow(self._hint("Turning off <i>Keep me signed in</i> removes the saved sign-in when you "
                               "press Apply; you stay signed in until the app closes."))

        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(account)
        layout.addWidget(picture)
        layout.addWidget(options)
        self.refresh_account()
        return w

    def refresh_account(self) -> None:
        self.account_label.setText("<br>".join(html.escape(line) for line in self._account_status()))
        signed_in = self._is_signed_in()
        self.sign_in_btn.setText("Switch account…" if signed_in else "Sign in…")
        self.sign_in_btn.setEnabled(self._sign_in is not None)
        self.sign_out_btn.setEnabled(signed_in and self._sign_out is not None)

    def _do_sign_in(self) -> None:
        if self._sign_in:
            self._sign_in()
        self.refresh_account()

    def _do_sign_out(self) -> None:
        if self._sign_out:
            self._sign_out()
        self.refresh_account()

    def _appearance_tab(self) -> QWidget:
        w = QWidget()
        # The theme is chosen with picture cards; the (hidden) list keeps the value.
        self.theme = QComboBox(w)
        self.theme.setVisible(False)
        for key, label in themes.CHOICES:
            self.theme.addItem(label, key)
        self.theme_picker = ThemePicker()
        self.theme_picker.set_ui_theme(theming.current_theme())
        self.theme_picker.picked.connect(lambda k: self.theme.setCurrentIndex(self.theme.findData(k)))
        self.theme.currentIndexChanged.connect(lambda _i: self.theme_picker.select(self.theme.currentData()))
        self.font_size = QSpinBox()
        self.font_size.setRange(*LIMITS["preview_font_size"])
        self.font_size.setSuffix(" pt")
        self.markdown = QCheckBox("Format Markdown typed into Notion (## headings, - lists, **bold**…)")
        self.hover = QCheckBox("Preview notes and pages on hover")
        self.hover_delay = QSpinBox()
        self.hover_delay.setRange(*LIMITS["hover_delay_ms"])
        self.hover_delay.setSingleStep(100)
        self.hover_delay.setSuffix(" ms")
        self.hover.toggled.connect(self.hover_delay.setEnabled)
        theme_card = self._card("Theme")
        tl = QVBoxLayout(theme_card)
        tl.addWidget(self.theme_picker)
        reading = self._card("Reading")
        form = QFormLayout(reading)
        form.addRow("Text size", self.font_size)
        form.addRow(self.markdown)
        form.addRow(self.hover)
        form.addRow("Hover delay", self.hover_delay)
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(theme_card)
        layout.addWidget(reading)
        return w

    def _export_tab(self) -> QWidget:
        w = QWidget()
        self.fmt = QComboBox()
        self.fmt.addItem("Markdown (.md)", "markdown")
        self.fmt.addItem("HTML (.html)", "html")
        self.fmt.addItem("Word document (.docx)", "docx")
        self.layout_combo = QComboBox()
        self.layout_combo.addItem("One combined document", False)
        self.layout_combo.addItem("One file per note + index", True)
        self.scope = QComboBox()
        self.scope.addItem("Ticked notes", True)
        self.scope.addItem("All notes shown", False)
        self.props = QCheckBox("Include database properties")
        self.body = QCheckBox("Include page content")
        self.export_md = QCheckBox("Format Markdown typed into Notion")
        self.export_dir = QLineEdit()
        self.export_dir.setMinimumWidth(320)
        self.export_dir.setPlaceholderText("Documents (default)")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        folder = QHBoxLayout()
        folder.addWidget(self.export_dir, 1)
        folder.addWidget(browse)
        what = self._card("File")
        form = QFormLayout(what)
        form.addRow("Format", self.fmt)
        form.addRow("Layout", self.layout_combo)
        form.addRow("Export", self.scope)
        form.addRow("Default folder", folder)
        form.addRow(self._hint("Leave the folder empty to use Documents."))
        content = self._card("Content")
        cl = QVBoxLayout(content)
        for box in (self.props, self.body, self.export_md):
            cl.addWidget(box)
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(what)
        layout.addWidget(content)
        return w

    def _changelog_tab(self, view_change_logs) -> QWidget:
        w = QWidget()
        self.cl_enabled = QCheckBox("Write a change log when workspaces are refreshed (F5)")
        self.cl_feeds = QCheckBox("Write a change log when a page or database is loaded or reloaded (Ctrl+R)")
        self.cl_rows = QCheckBox("Compare the notes inside databases, not only the list of pages")
        self.cl_contents = QCheckBox("Compare each note's page content and log it in full when it changes "
                                     "(downloads new and edited notes)")
        self.cl_rows.toggled.connect(self.cl_contents.setEnabled)
        self.cl_always = QCheckBox("Write a log even when nothing changed")
        self.cl_dir = QLineEdit()
        self.cl_dir.setMinimumWidth(320)
        self.cl_dir.setPlaceholderText(str(changelog.default_log_dir()))
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse_logs)
        open_folder = QPushButton("Open")
        open_folder.clicked.connect(self._open_logs)
        folder = QHBoxLayout()
        folder.addWidget(self.cl_dir, 1)
        folder.addWidget(browse)
        folder.addWidget(open_folder)
        when = self._card("When to write a log")
        wl = QVBoxLayout(when)
        for box in (self.cl_enabled, self.cl_feeds, self.cl_rows, self.cl_contents, self.cl_always):
            wl.addWidget(box)
        where = self._card("Where")
        form = QFormLayout(where)
        form.addRow("Log folder", folder)
        form.addRow(self._hint(
            "Logs cover your own and guest workspaces and list pages, databases and notes that were "
            "added, renamed, edited or removed, and who made each change when Notion shares it. File names "
            "show the workspace and the time, e.g. <i>Change log - Acme Corp (guest) - 2026-10-08 "
            "14-32-05.md</i>. The first refresh of a workspace records a starting point."))
        if view_change_logs:
            b = QPushButton("View change logs…")
            b.clicked.connect(view_change_logs)
            row = QHBoxLayout()
            row.addWidget(b)
            row.addStretch(1)
            form.addRow(row)
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(when)
        layout.addWidget(where)
        return w

    def _offline_tab(self, offline_info, clear_offline) -> QWidget:
        w = QWidget()
        self.off_enabled = QCheckBox("Keep a copy of what I open, to read it without a connection")
        self.off_contents = QCheckBox("Also save every note's page content when a page or database loads "
                                      "(slower, uses more space)")
        self.off_enabled.toggled.connect(self.off_contents.setEnabled)
        self._offline_info = offline_info
        self.off_info = QLabel()
        self.off_info.setWordWrap(True)
        self.off_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        keep = self._card("Saved copies")
        form = QFormLayout(keep)
        form.addRow(self.off_enabled)
        form.addRow(self.off_contents)
        form.addRow(self._hint("Copies are kept in a local SQLite database, per account. When Notion cannot be "
                               "reached, the app opens them instead (the title says <i>saved copy</i>). Press F5 "
                               "to reconnect. Change logs are only written while online."))
        stored = self._card("On this computer")
        form = QFormLayout(stored)
        form.addRow(self.off_info)
        if clear_offline:
            b = QPushButton("Delete all offline copies…")
            b.clicked.connect(lambda: self._confirm("Delete every saved copy (all accounts) from this computer?",
                                                    lambda: (clear_offline(), self._refresh_offline())))
            row = QHBoxLayout()
            row.addWidget(b)
            row.addStretch(1)
            form.addRow(row)
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(keep)
        layout.addWidget(stored)
        self._refresh_offline()
        return w

    def _updates_tab(self, check_updates) -> QWidget:
        w = QWidget()
        self.upd_check = QComboBox()
        for key, label in updates.CHECKS:
            self.upd_check.addItem(label, key)
        self.upd_action = QComboBox()
        for key, label in updates.ACTIONS:
            self.upd_action.addItem(label, key)
        when = self._card("New versions")
        form = QFormLayout(when)
        form.addRow("Check for updates", self.upd_check)
        form.addRow("When there is one", self.upd_action)
        form.addRow(self._hint("New versions come from the app's GitHub releases. Nothing about you or your Notion "
                               "account is sent. Installing closes the app, updates it and opens it again; "
                               "your settings, sign-in and saved notes are kept."
                               + ("" if updates.can_install() else
                                  " <i>This copy runs from the source code, so it shows new versions but cannot "
                                  "install them.</i>")))
        this = self._card("This version")
        form = QFormLayout(this)
        self.upd_info = QLabel()
        self.upd_info.setWordWrap(True)
        form.addRow(self.upd_info)
        row = QHBoxLayout()
        if check_updates:
            now = QPushButton("Check for updates now")
            now.clicked.connect(lambda: (check_updates(), self._refresh_updates()))
            row.addWidget(now)
        self.upd_forget = QPushButton("Stop skipping")
        self.upd_forget.setToolTip("Offer the skipped version again")
        self.upd_forget.clicked.connect(self._forget_skipped)
        row.addWidget(self.upd_forget)
        notes = QPushButton("Release notes")
        notes.setObjectName("linkButton")
        notes.setCursor(Qt.CursorShape.PointingHandCursor)
        notes.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(updates.RELEASES_PAGE)))
        row.addWidget(notes)
        row.addStretch(1)
        form.addRow(row)
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(when)
        layout.addWidget(this)
        layout.addStretch(1)
        return w

    def _refresh_updates(self, p: Optional[Preferences] = None) -> None:
        p = p or self._base
        skipped = getattr(self, "_skipped", p.update_skipped)
        lines = [f"You have version {__version__}.", updates.checked_text(p.update_last_check) + "."]
        if skipped:
            lines.append(f"Version {skipped} is skipped: you are not told about it.")
        self.upd_info.setText("<br>".join(html.escape(line) for line in lines))
        self.upd_forget.setVisible(bool(skipped))

    def _forget_skipped(self) -> None:
        self._skipped = ""
        self._refresh_updates()

    def _refresh_offline(self) -> None:
        self.off_info.setText(self._offline_info() if self._offline_info else "")

    # ------------------------------------------------------------- values
    def set_values(self, p: Preferences) -> None:
        self.reopen.setChecked(p.reopen_last_feed)
        self.recent_limit.setValue(p.recent_limit)
        self.theme.setCurrentIndex(max(0, self.theme.findData(p.theme)))
        self.font_size.setValue(p.preview_font_size)
        self.markdown.setChecked(p.interpret_markdown)
        self.hover.setChecked(p.hover_preview)
        self.hover_delay.setValue(p.hover_delay_ms)
        self.hover_delay.setEnabled(p.hover_preview)
        e = p.export_options
        self.fmt.setCurrentIndex(max(0, self.fmt.findData(e.fmt)))
        self.layout_combo.setCurrentIndex(1 if e.per_entry else 0)
        self.scope.setCurrentIndex(0 if e.checked_only else 1)
        self.props.setChecked(e.include_properties)
        self.body.setChecked(e.include_body)
        self.export_md.setChecked(e.interpret_markdown)
        self.export_dir.setText(p.export_dir)
        self.remember_sign_in.setChecked(p.remember_sign_in)
        self.auto_sign_in.setChecked(p.auto_sign_in)
        self.auto_sign_in.setEnabled(p.remember_sign_in)
        self.login_method.setCurrentIndex(max(0, self.login_method.findData(p.login_method)))
        self.clear_browser.setChecked(p.clear_browser_on_sign_out)
        self._avatar_file = p.avatar_file
        self.avatar_source.setCurrentIndex(max(0, self.avatar_source.findData(p.avatar)))
        self._picture_changed()
        self.cl_enabled.setChecked(p.changelog_enabled)
        self.cl_feeds.setChecked(p.changelog_feeds)
        self.cl_rows.setChecked(p.changelog_rows)
        self.cl_contents.setChecked(p.changelog_contents)
        self.cl_contents.setEnabled(p.changelog_rows)
        self.cl_always.setChecked(p.changelog_always)
        self.cl_dir.setText(p.changelog_dir)
        self.off_enabled.setChecked(p.offline_enabled)
        self.off_contents.setChecked(p.offline_contents)
        self.off_contents.setEnabled(p.offline_enabled)
        self.upd_check.setCurrentIndex(max(0, self.upd_check.findData(p.update_check)))
        self.upd_action.setCurrentIndex(max(0, self.upd_action.findData(p.update_action)))
        self._skipped = p.update_skipped
        self._refresh_updates(p)

    def values(self) -> Preferences:
        export = ExportOptions(
            fmt=self.fmt.currentData(), per_entry=bool(self.layout_combo.currentData()),
            checked_only=bool(self.scope.currentData()), include_properties=self.props.isChecked(),
            include_body=self.body.isChecked(), interpret_markdown=self.export_md.isChecked(),
        )
        return replace(self._base, reopen_last_feed=self.reopen.isChecked(), recent_limit=self.recent_limit.value(),
                       theme=self.theme.currentData(), preview_font_size=self.font_size.value(),
                       interpret_markdown=self.markdown.isChecked(), hover_preview=self.hover.isChecked(),
                       hover_delay_ms=self.hover_delay.value(), export_options=export,
                       export_dir=self.export_dir.text().strip(),
                       remember_sign_in=self.remember_sign_in.isChecked(),
                       auto_sign_in=self.auto_sign_in.isChecked(),
                       login_method=self.login_method.currentData(),
                       clear_browser_on_sign_out=self.clear_browser.isChecked(),
                       avatar=self.avatar_source.currentData(), avatar_file=self._avatar_file,
                       changelog_enabled=self.cl_enabled.isChecked(), changelog_feeds=self.cl_feeds.isChecked(),
                       changelog_rows=self.cl_rows.isChecked(), changelog_always=self.cl_always.isChecked(),
                       changelog_contents=self.cl_contents.isChecked(),
                       changelog_dir=self.cl_dir.text().strip(),
                       offline_enabled=self.off_enabled.isChecked(),
                       offline_contents=self.off_contents.isChecked(),
                       update_check=self.upd_check.currentData(), update_action=self.upd_action.currentData(),
                       update_skipped=getattr(self, "_skipped", self._base.update_skipped)).normalized()

    # ------------------------------------------------------------ actions
    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Default export folder", self.export_dir.text())
        if folder:
            self.export_dir.setText(folder)

    def _picture_changed(self) -> None:
        own = self.avatar_source.currentData() == "file"
        self.avatar_choose.setVisible(own)
        name = self._avatar_file.rsplit("\\", 1)[-1].rsplit("/", 1)[-1] if self._avatar_file else ""
        self.avatar_name.setText(("Chosen: " + name) if own and name else
                                 "No picture chosen yet: press Choose picture…" if own else "")
        self.avatar_name.setVisible(own)

    def _choose_picture(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Profile picture", "", avatar.PICTURE_FILTER)
        if not path:
            return
        try:
            self._avatar_file = avatar.keep_picture(path)
        except (images.ImageError, OSError) as exc:
            QMessageBox.warning(self, "Profile picture", str(exc))
            return
        self._picture_changed()

    def _log_folder(self):
        return replace(self._base, changelog_dir=self.cl_dir.text().strip()).changelog_folder

    def _browse_logs(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Change log folder", str(self._log_folder()))
        if folder:
            self.cl_dir.setText(folder)

    def _open_logs(self) -> None:
        folder = self._log_folder()
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _confirm(self, question: str, callback: Callable[[], None]) -> None:
        if QMessageBox.question(self, "Settings", question) == QMessageBox.StandardButton.Yes:
            callback()

    def _apply(self) -> None:
        self._base = self.values()
        self.applied.emit(self._base)

    def _ok(self) -> None:
        self._apply()
        self.accept()
