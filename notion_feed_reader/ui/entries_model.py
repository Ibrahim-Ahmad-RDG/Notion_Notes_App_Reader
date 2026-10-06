"""Table model listing the release notes of the loaded feed."""
from __future__ import annotations

from typing import Any, Optional

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt

from notion_feed_reader import feed_view
from notion_feed_reader.feed_view import FieldFilter
from notion_feed_reader.models import Entry, Feed

SORT_ROLE = Qt.ItemDataRole.UserRole
ENTRY_ROLE = Qt.ItemDataRole.UserRole + 1


class EntriesModel(QAbstractTableModel):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.feed: Optional[Feed] = None
        self.columns: list[str] = []
        self.checked: set[str] = set()

    def set_feed(self, feed: Optional[Feed]) -> None:
        self.beginResetModel()
        self.feed = feed
        self.checked = set()
        self.columns = (["Title"] + feed.property_names + ["Created", "Last edited"]) if feed else []
        self.endResetModel()

    @property
    def entries(self) -> list[Entry]:
        return self.feed.entries if self.feed else []

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.entries)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.columns)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.columns[section]
        return None

    def _text(self, entry: Entry, column: int) -> str:
        name = self.columns[column]
        if column == 0:
            return entry.title
        if column == len(self.columns) - 2:
            return entry.created_time.strftime("%Y-%m-%d %H:%M") if entry.created_time else ""
        if column == len(self.columns) - 1:
            return entry.last_edited_time.strftime("%Y-%m-%d %H:%M") if entry.last_edited_time else ""
        return entry.properties.get(name, "")

    def _sort_key(self, entry: Entry, column: int) -> Any:
        text = self._text(entry, column)
        ptype = self.feed.property_types.get(self.columns[column], "") if self.feed else ""
        if ptype == "number":
            try:
                return float(text)
            except ValueError:
                return float("-inf")
        return text.lower()

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        entry = self.entries[index.row()]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return self._text(entry, index.column())
        if role == Qt.ItemDataRole.CheckStateRole and index.column() == 0:
            return Qt.CheckState.Checked if entry.id in self.checked else Qt.CheckState.Unchecked
        if role == SORT_ROLE:
            return self._sort_key(entry, index.column())
        if role == ENTRY_ROLE:
            return entry
        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if index.column() == 0:
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        return flags

    def setData(self, index: QModelIndex, value: Any, role: int = Qt.ItemDataRole.EditRole) -> bool:  # noqa: N802
        if role == Qt.ItemDataRole.CheckStateRole and index.column() == 0:
            entry = self.entries[index.row()]
            if Qt.CheckState(value) == Qt.CheckState.Checked:
                self.checked.add(entry.id)
            else:
                self.checked.discard(entry.id)
            self.dataChanged.emit(index, index, [role])
            return True
        return False

    def set_checked(self, entries: list[Entry], checked: bool) -> None:
        ids = {e.id for e in entries}
        self.checked = (self.checked | ids) if checked else (self.checked - ids)
        if self.entries:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.entries) - 1, 0),
                                  [Qt.ItemDataRole.CheckStateRole])

    def default_sort_column(self) -> int:
        """Prefer a date property such as 'Release date', else 'Created'."""
        if not self.feed:
            return 0
        for i, name in enumerate(self.columns[1:-2], start=1):
            if self.feed.property_types.get(name) == "date":
                return i
        return len(self.columns) - 2


class EntriesProxy(QSortFilterProxyModel):
    """Sorts, and filters by the quick text filter plus field filters."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setSortRole(SORT_ROLE)
        self.text = ""
        self.field_filters: list[FieldFilter] = []

    def set_filters(self, text: str, field_filters: list[FieldFilter]) -> None:
        self.text = text
        self.field_filters = list(field_filters)
        self.invalidate()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:  # noqa: N802
        model: EntriesModel = self.sourceModel()
        if not model.feed:
            return True
        return feed_view.passes(model.feed, model.entries[source_row], self.text, self.field_filters)

    def visible_entries(self) -> list[Entry]:
        return [self.data(self.index(r, 0), ENTRY_ROLE) for r in range(self.rowCount())]
