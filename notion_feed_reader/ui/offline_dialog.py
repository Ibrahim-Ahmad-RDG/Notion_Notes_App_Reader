"""Offline library window (PyQt6 edition): the pages and databases saved for use without a connection."""
from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout,
)

from notion_feed_reader.offline import OfflineStore, SavedFeed

COLUMNS = ["Page or database", "Workspace", "Notes", "Page content saved", "Saved"]
FEED_ROLE = Qt.ItemDataRole.UserRole


def size_text(size: int) -> str:
    return f"{size / 1_048_576:.1f} MB" if size >= 1_048_576 else f"{max(1, size // 1024)} KB"


class OfflineDialog(QDialog):
    def __init__(self, store: OfflineStore, account: str, parent=None, *,
                 open_feed: Optional[Callable[[str], None]] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Offline library")
        self.resize(900, 520)
        self.store, self.account, self.open_feed = store, account, open_feed

        intro = QLabel("Pages and databases you have opened are saved on this computer, so you can read, "
                       "filter and export them without a connection. Use <b>File → Save for offline use</b> "
                       "to also save every note's page content.")
        intro.setWordWrap(True)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(COLUMNS)
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.itemActivated.connect(lambda _item, _col: self._open())
        self.tree.currentItemChanged.connect(lambda *_: self._update_buttons())
        self.summary = QLabel()

        self.open_btn = QPushButton("Open")
        self.open_btn.clicked.connect(self._open)
        self.delete_btn = QPushButton("Delete")
        self.delete_btn.clicked.connect(self._delete)
        clear = QPushButton("Clear all…")
        clear.clicked.connect(self._clear)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        for b in (self.open_btn, self.delete_btn, clear):
            buttons.addWidget(b)
        buttons.addStretch(1)
        buttons.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(self.tree, 1)
        layout.addWidget(self.summary)
        layout.addLayout(buttons)
        self.reload()

    def reload(self) -> None:
        self.tree.clear()
        feeds = self.store.saved_feeds(self.account)
        for f in feeds:
            item = QTreeWidgetItem([f.title, f.workspace, str(f.notes), f"{f.contents} of {f.notes}",
                                    f.saved_at.replace("T", " ")[:16]])
            item.setData(0, FEED_ROLE, f)
            for col in (2, 3):
                item.setTextAlignment(col, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tree.addTopLevelItem(item)
        for col in range(1, len(COLUMNS)):
            self.tree.resizeColumnToContents(col)
        if feeds:
            self.tree.setCurrentItem(self.tree.topLevelItem(0))
        self.summary.setText(f"{len(feeds)} saved · {size_text(self.store.size_bytes())} on disk · "
                             f"{self.store.path}")
        self._update_buttons()

    def current(self) -> Optional[SavedFeed]:
        item = self.tree.currentItem()
        return item.data(0, FEED_ROLE) if item else None

    def _update_buttons(self) -> None:
        on = self.current() is not None
        self.open_btn.setEnabled(on and self.open_feed is not None)
        self.delete_btn.setEnabled(on)

    def _open(self) -> None:
        f = self.current()
        if f and self.open_feed:
            self.open_feed(f.id)
            self.accept()

    def _delete(self) -> None:
        f = self.current()
        if f and QMessageBox.question(self, "Offline library", f"Delete the saved copy of “{f.title}”?") \
                == QMessageBox.StandardButton.Yes:
            self.store.delete_feed(self.account, f.id)
            self.reload()

    def _clear(self) -> None:
        if QMessageBox.question(self, "Offline library",
                                "Delete every saved copy (all accounts) from this computer?") \
                == QMessageBox.StandardButton.Yes:
            self.store.clear()
            self.reload()
