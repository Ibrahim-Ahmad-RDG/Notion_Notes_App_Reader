"""Settings dialog (PyQt6 edition)."""
from __future__ import annotations

from dataclasses import replace
from typing import Callable, Optional

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from notion_feed_reader import themes
from notion_feed_reader.export import ExportOptions
from notion_feed_reader.preferences import LIMITS, Preferences


class SettingsDialog(QDialog):
    """Edits Preferences. ``applied`` is emitted on Apply and OK."""

    applied = pyqtSignal(object)  # Preferences

    def __init__(self, prefs: Preferences, parent=None, *,
                 clear_recent: Optional[Callable[[], None]] = None,
                 clear_filters: Optional[Callable[[], None]] = None,
                 open_data_folder: Optional[Callable[[], None]] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(520)
        self._base = prefs

        tabs = QTabWidget()
        tabs.addTab(self._general_tab(clear_recent, clear_filters, open_data_folder), "General")
        tabs.addTab(self._appearance_tab(), "Appearance")
        tabs.addTab(self._export_tab(), "Export")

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
        self.reopen = QCheckBox("Reopen the last release notes when the app starts")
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

    def _appearance_tab(self) -> QWidget:
        w = QWidget()
        self.theme = QComboBox()
        for key, label in themes.CHOICES:
            self.theme.addItem(label, key)
        self.font_size = QSpinBox()
        self.font_size.setRange(*LIMITS["preview_font_size"])
        self.font_size.setSuffix(" pt")
        self.markdown = QCheckBox("Format Markdown typed into Notion (## headings, - lists, **bold**…)")
        self.hover = QCheckBox("Preview release notes and pages on hover")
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
        self.layout_combo = QComboBox()
        self.layout_combo.addItem("One combined document", False)
        self.layout_combo.addItem("One file per release note + index", True)
        self.scope = QComboBox()
        self.scope.addItem("Ticked release notes", True)
        self.scope.addItem("All release notes shown", False)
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

    # ------------------------------------------------------------- values
    def set_values(self, p: Preferences) -> None:
        self.reopen.setChecked(p.reopen_last)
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

    def values(self) -> Preferences:
        export = ExportOptions(
            fmt=self.fmt.currentData(), per_entry=bool(self.layout_combo.currentData()),
            checked_only=bool(self.scope.currentData()), include_properties=self.props.isChecked(),
            include_body=self.body.isChecked(), interpret_markdown=self.export_md.isChecked(),
        )
        return replace(self._base, reopen_last=self.reopen.isChecked(), recent_limit=self.recent_limit.value(),
                       theme=self.theme.currentData(), preview_font_size=self.font_size.value(),
                       interpret_markdown=self.markdown.isChecked(), hover_preview=self.hover.isChecked(),
                       hover_delay_ms=self.hover_delay.value(), export_options=export,
                       export_dir=self.export_dir.text().strip()).normalized()

    # ------------------------------------------------------------ actions
    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Default export folder", self.export_dir.text())
        if folder:
            self.export_dir.setText(folder)

    def _confirm(self, question: str, callback: Callable[[], None]) -> None:
        if QMessageBox.question(self, "Settings", question) == QMessageBox.StandardButton.Yes:
            callback()

    def _apply(self) -> None:
        self._base = self.values()
        self.applied.emit(self._base)

    def _ok(self) -> None:
        self._apply()
        self.accept()
