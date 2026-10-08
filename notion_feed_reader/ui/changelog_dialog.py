"""Change log viewer (PyQt6 edition): browse, read, open and delete the logs."""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QSplitter, QTextBrowser, QVBoxLayout,
)

from notion_feed_reader.changelog import LogFile, list_logs

ALL = "All workspaces"
LOG_ROLE = Qt.ItemDataRole.UserRole


class ChangeLogDialog(QDialog):
    def __init__(self, folder: Path, parent=None, *, workspace: str = "",
                 open_settings: Optional[Callable[[], None]] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Change logs")
        self.resize(1120, 680)
        self.folder = folder

        self.workspace = QComboBox()
        self.workspace.setMinimumWidth(260)
        self.workspace.currentIndexChanged.connect(self._fill_list)
        self.folder_label = QLabel()
        self.folder_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        top = QHBoxLayout()
        top.addWidget(QLabel("Workspace:"))
        top.addWidget(self.workspace)
        top.addSpacing(12)
        top.addWidget(self.folder_label, 1)

        self.list = QListWidget()
        self.list.setWordWrap(True)  # long workspace/page names wrap instead of being cut off
        self.list.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.list.currentItemChanged.connect(self._show)
        self.list.itemActivated.connect(lambda _item: self._open())
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        split = QSplitter()
        split.addWidget(self.list)
        split.addWidget(self.view)
        split.setSizes([380, 740])

        buttons = QHBoxLayout()
        self.open_btn = QPushButton("Open")
        self.open_btn.setToolTip("Open the log in your Markdown editor or text editor")
        self.open_btn.clicked.connect(self._open)
        folder_btn = QPushButton("Open folder")
        folder_btn.clicked.connect(self._open_folder)
        self.delete_btn = QPushButton("Delete")
        self.delete_btn.clicked.connect(self._delete)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.reload)
        for b in (self.open_btn, folder_btn, self.delete_btn, refresh):
            buttons.addWidget(b)
        if open_settings:
            settings = QPushButton("Settings…")
            settings.clicked.connect(open_settings)
            buttons.addWidget(settings)
        buttons.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        buttons.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(split, 1)
        layout.addLayout(buttons)
        self.logs: list[LogFile] = []
        self.reload(workspace)

    # ----------------------------------------------------------------- data
    def set_folder(self, folder: Path) -> None:
        self.folder = folder
        self.reload()

    def reload(self, workspace: str = "") -> None:
        keep = workspace or self.workspace.currentText()
        self.logs = list_logs(self.folder)
        self.folder_label.setText(f"<small>Folder: {self.folder}</small>")
        names = sorted({log.workspace_name for log in self.logs}, key=str.lower)
        self.workspace.blockSignals(True)
        self.workspace.clear()
        self.workspace.addItems([ALL] + names)
        self.workspace.setCurrentIndex(max(0, self.workspace.findText(keep)))
        self.workspace.blockSignals(False)
        self._fill_list()

    def _fill_list(self) -> None:
        chosen = self.workspace.currentText()
        self.list.clear()
        for log in self.logs:
            if chosen not in ("", ALL) and log.workspace_name != chosen:
                continue
            item = QListWidgetItem(f"{log.when:%Y-%m-%d %H:%M:%S}\n{log.workspace}")
            item.setData(LOG_ROLE, log)
            item.setToolTip(log.path.name)
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)
        else:
            self.view.setMarkdown("_No change logs yet._\n\nRefresh the workspaces (F5) or load a page or "
                                  "database: the first time records a starting point, later times list "
                                  "what changed.")
        self._update_buttons()

    def current(self) -> Optional[LogFile]:
        item = self.list.currentItem()
        return item.data(LOG_ROLE) if item else None

    def _show(self, *_args) -> None:
        log = self.current()
        if log:
            try:
                self.view.setMarkdown(log.path.read_text(encoding="utf-8"))
            except OSError as exc:
                self.view.setPlainText(f"Could not read {log.path.name}: {exc}")
        self._update_buttons()

    def _update_buttons(self) -> None:
        on = self.current() is not None
        self.open_btn.setEnabled(on)
        self.delete_btn.setEnabled(on)

    # -------------------------------------------------------------- actions
    def _open(self) -> None:
        log = self.current()
        if log:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(log.path)))

    def _open_folder(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder)))

    def _delete(self) -> None:
        log = self.current()
        if not log or QMessageBox.question(self, "Change logs", f"Delete {log.path.name}?") \
                != QMessageBox.StandardButton.Yes:
            return
        try:
            log.path.unlink()
        except OSError as exc:
            QMessageBox.warning(self, "Change logs", f"Could not delete the log: {exc}")
        row = self.list.currentRow()
        self.reload()
        if self.list.count():
            self.list.setCurrentRow(min(row, self.list.count() - 1))
