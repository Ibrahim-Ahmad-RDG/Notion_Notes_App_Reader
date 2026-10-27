"""Settings dialog (PyQt6 edition)."""
from __future__ import annotations

from dataclasses import replace
from typing import Callable, Optional

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from notion_feed_reader import changelog, themes
from notion_feed_reader.export import ExportOptions
from notion_feed_reader.preferences import LIMITS, LOGIN_METHODS, Preferences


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
                 clear_offline: Optional[Callable[[], None]] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(560)
        self._base = prefs
        self._account_status = account_status or (lambda: ["Not signed in."])
        self._is_signed_in = is_signed_in or (lambda: False)
        self._sign_in, self._sign_out = sign_in, sign_out

        self.tabs = tabs = QTabWidget()
        tabs.addTab(self._general_tab(clear_recent, clear_filters, open_data_folder), "General")
        tabs.addTab(self._account_tab(), "Account")
        tabs.addTab(self._appearance_tab(), "Appearance")
        tabs.addTab(self._export_tab(), "Export")
        tabs.addTab(self._changelog_tab(view_change_logs), "Change log")
        tabs.addTab(self._offline_tab(offline_info, clear_offline), "Offline")

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
                                   | QDialogButtonBox.StandardButton.Apply
                                   | QDialogButtonBox.StandardButton.RestoreDefaults)
        buttons.accepted.connect(self._ok)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self._apply)
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(
            lambda: self.set_values(Preferences()))

        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(buttons)
        self.set_values(prefs)

    # --------------------------------------------------------------- tabs
    def _general_tab(self, clear_recent, clear_filters, open_data_folder) -> QWidget:
        w = QWidget()
        self.reopen = QCheckBox("Reopen what I was viewing last time (otherwise the app starts on an empty page)")
        self.recent_limit = QSpinBox()
        self.recent_limit.setRange(*LIMITS["recent_limit"])
        self.recent_limit.setSuffix(" items")
        form = QFormLayout()
        form.addRow(self.reopen)
        form.addRow("Recent list keeps", self.recent_limit)
        form.addRow(QLabel("<small>Pinned items are always kept.</small>"))

        data = QGroupBox("Saved data")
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
        layout.addLayout(form)
        layout.addWidget(data)
        layout.addStretch(1)
        return w

    def _account_tab(self) -> QWidget:
        w = QWidget()
        account = QGroupBox("Account")
        al = QVBoxLayout(account)
        self.account_label = QLabel()
        self.account_label.setWordWrap(True)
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

        options = QGroupBox("Login options")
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
        form.addRow(QLabel("<small>Turning off <i>Keep me signed in</i> removes the saved sign-in when you "
                           "press Apply; you stay signed in until the app closes.</small>"))

        layout = QVBoxLayout(w)
        layout.addWidget(account)
        layout.addWidget(options)
        layout.addStretch(1)
        self.refresh_account()
        return w

    def refresh_account(self) -> None:
        self.account_label.setText("<br>".join(self._account_status()))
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
        self.theme = QComboBox()
        for key, label in themes.CHOICES:
            self.theme.addItem(label, key)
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
        form = QFormLayout(w)
        form.addRow("Theme", self.theme)
        form.addRow("Preview text size", self.font_size)
        form.addRow(self.markdown)
        form.addRow(self.hover)
        form.addRow("Hover delay", self.hover_delay)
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
        self.export_dir.setPlaceholderText("Documents (default)")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        folder = QHBoxLayout()
        folder.addWidget(self.export_dir, 1)
        folder.addWidget(browse)
        form = QFormLayout(w)
        form.addRow(QLabel("Defaults for the Export dialog:"))
        form.addRow("Format", self.fmt)
        form.addRow("Layout", self.layout_combo)
        form.addRow("Export", self.scope)
        form.addRow(self.props)
        form.addRow(self.body)
        form.addRow(self.export_md)
        form.addRow("Default folder", folder)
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
        self.cl_dir.setPlaceholderText(str(changelog.default_log_dir()))
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse_logs)
        open_folder = QPushButton("Open")
        open_folder.clicked.connect(self._open_logs)
        folder = QHBoxLayout()
        folder.addWidget(self.cl_dir, 1)
        folder.addWidget(browse)
        folder.addWidget(open_folder)
        form = QFormLayout(w)
        form.addRow(self.cl_enabled)
        form.addRow(self.cl_feeds)
        form.addRow(self.cl_rows)
        form.addRow(self.cl_contents)
        form.addRow(self.cl_always)
        form.addRow("Log folder", folder)
        note = QLabel(
            "<small>Logs cover your own and guest workspaces and list pages, databases and notes that were "
            "added, renamed, edited or removed, and who made each change when Notion shares it. File names "
            "show the workspace and the time, e.g. <i>Change log - Acme Corp (guest) - 2026-10-08 "
            "14-32-05.md</i>. The first refresh of a workspace records a starting point.</small>")
        note.setWordWrap(True)
        form.addRow(note)
        if view_change_logs:
            b = QPushButton("View change logs…")
            b.clicked.connect(view_change_logs)
            row = QHBoxLayout()
            row.addWidget(b)
            row.addStretch(1)
            form.addRow(row)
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
        form = QFormLayout(w)
        form.addRow(self.off_enabled)
        form.addRow(self.off_contents)
        note = QLabel("<small>Copies are kept in a local SQLite database, per account. When Notion cannot be "
                      "reached, the app opens them instead (the title says <i>saved copy</i>). Press F5 to "
                      "reconnect. Change logs are only written while online.</small>")
        note.setWordWrap(True)
        form.addRow(note)
        form.addRow(self.off_info)
        if clear_offline:
            b = QPushButton("Delete all offline copies…")
            b.clicked.connect(lambda: self._confirm("Delete every saved copy (all accounts) from this computer?",
                                                    lambda: (clear_offline(), self._refresh_offline())))
            row = QHBoxLayout()
            row.addWidget(b)
            row.addStretch(1)
            form.addRow(row)
        self._refresh_offline()
        return w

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
                       changelog_enabled=self.cl_enabled.isChecked(), changelog_feeds=self.cl_feeds.isChecked(),
                       changelog_rows=self.cl_rows.isChecked(), changelog_always=self.cl_always.isChecked(),
                       changelog_contents=self.cl_contents.isChecked(),
                       changelog_dir=self.cl_dir.text().strip(),
                       offline_enabled=self.off_enabled.isChecked(),
                       offline_contents=self.off_contents.isChecked()).normalized()

    # ------------------------------------------------------------ actions
    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Default export folder", self.export_dir.text())
        if folder:
            self.export_dir.setText(folder)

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
