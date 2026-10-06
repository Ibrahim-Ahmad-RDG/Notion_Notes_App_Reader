"""Field filters for the release-notes table (PyQt6 edition)."""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QDate, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox, QDateEdit, QHBoxLayout, QLabel, QLineEdit, QPushButton, QToolButton, QVBoxLayout, QWidget,
)

from notion_feed_reader import feed_view
from notion_feed_reader.feed_view import NO_VALUE_OPERATORS, OPERATORS, FieldFilter
from notion_feed_reader.models import Feed


class FilterRow(QWidget):
    changed = pyqtSignal()
    remove_requested = pyqtSignal(object)

    def __init__(self, feed: Feed, flt: FieldFilter, parent=None) -> None:
        super().__init__(parent)
        self.feed = feed
        self.field = QComboBox()
        self.field.addItems(feed_view.columns(feed))
        self.field.setMinimumWidth(150)
        self.op = QComboBox()
        self.op.setMinimumWidth(130)
        self.value_box = QHBoxLayout()
        self.value_box.setContentsMargins(0, 0, 0, 0)
        self.value_widget: Optional[QWidget] = None
        remove = QToolButton()
        remove.setText("✕")
        remove.setToolTip("Remove this filter")
        remove.clicked.connect(lambda: self.remove_requested.emit(self))

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel("Where"))
        row.addWidget(self.field)
        row.addWidget(self.op)
        row.addLayout(self.value_box, 1)
        row.addWidget(remove)

        self.field.setCurrentText(flt.field)
        self._fill_ops(flt.op)
        self._build_value(flt.value)
        self.field.currentTextChanged.connect(self._on_field)
        self.op.currentTextChanged.connect(self._on_op)

    def kind(self) -> str:
        return feed_view.field_kind(self.feed, self.field.currentText())

    def _fill_ops(self, current: str = "") -> None:
        self.op.blockSignals(True)
        self.op.clear()
        ops = OPERATORS[self.kind()]
        self.op.addItems(ops)
        self.op.setCurrentText(current if current in ops else ops[0])
        self.op.blockSignals(False)

    def _build_value(self, value: str = "") -> None:
        if self.value_widget:
            self.value_widget.deleteLater()
            self.value_widget = None
        kind = self.kind()
        if self.op.currentText() in NO_VALUE_OPERATORS:
            self.changed.emit()
            return
        if kind == "date":
            w = QDateEdit(calendarPopup=True)
            w.setDisplayFormat("yyyy-MM-dd")
            date = QDate.fromString(value, "yyyy-MM-dd")
            w.setDate(date if date.isValid() else QDate.currentDate())
            w.dateChanged.connect(lambda *_: self.changed.emit())
        elif kind in ("choice", "multi", "checkbox"):
            w = QComboBox()
            w.setEditable(kind != "checkbox")
            w.addItems(feed_view.distinct_values(self.feed, self.field.currentText()))
            if value:
                w.setCurrentText(value)
            elif kind != "checkbox":
                w.setCurrentIndex(-1)
            w.currentTextChanged.connect(lambda *_: self.changed.emit())
            if w.lineEdit():
                w.lineEdit().setPlaceholderText("value…")
        else:
            w = QLineEdit(value)
            w.setPlaceholderText("number…" if kind == "number" else "text…")
            w.textChanged.connect(lambda *_: self.changed.emit())
        self.value_widget = w
        self.value_box.addWidget(w)
        self.changed.emit()

    def _on_field(self) -> None:
        self._fill_ops()
        self._build_value()

    def _on_op(self) -> None:
        had_value = self.value_widget is not None
        needs_value = self.op.currentText() not in NO_VALUE_OPERATORS
        if had_value != needs_value:
            self._build_value(self.value())
        else:
            self.changed.emit()

    def value(self) -> str:
        w = self.value_widget
        if isinstance(w, QDateEdit):
            return w.date().toString("yyyy-MM-dd")
        if isinstance(w, QComboBox):
            return w.currentText()
        if isinstance(w, QLineEdit):
            return w.text()
        return ""

    def filter(self) -> FieldFilter:
        return FieldFilter(self.field.currentText(), self.op.currentText(), self.value())


class FilterPanel(QWidget):
    """A list of 'Where <field> <operator> <value>' rows; all must match."""

    changed = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.feed: Optional[Feed] = None
        self.rows: list[FilterRow] = []
        self.rows_layout = QVBoxLayout()
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.add_btn = QPushButton("+ Add filter")
        self.add_btn.clicked.connect(lambda: self.add_filter())
        clear = QPushButton("Clear all")
        clear.clicked.connect(self.clear)
        self.hint = QLabel("<small style='color:#777'>Release notes must match every filter.</small>")
        buttons = QHBoxLayout()
        buttons.addWidget(self.add_btn)
        buttons.addWidget(clear)
        buttons.addWidget(self.hint)
        buttons.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.addLayout(self.rows_layout)
        layout.addLayout(buttons)

    def set_feed(self, feed: Optional[Feed], filters: list[FieldFilter]) -> None:
        for row in self.rows:
            row.deleteLater()
        self.rows = []
        self.feed = feed
        self.add_btn.setEnabled(feed is not None)
        for f in filters:
            self.add_filter(f, notify=False)
        self.changed.emit()

    def add_filter(self, flt: Optional[FieldFilter] = None, notify: bool = True) -> None:
        if not self.feed:
            return
        if flt is None:
            names = self.feed.property_names or ["Title"]
            flt = FieldFilter(names[0], OPERATORS[feed_view.field_kind(self.feed, names[0])][0])
        row = FilterRow(self.feed, flt, self)
        row.changed.connect(self.changed)
        row.remove_requested.connect(self._remove)
        self.rows.append(row)
        self.rows_layout.addWidget(row)
        if notify:
            self.changed.emit()

    def _remove(self, row: FilterRow) -> None:
        self.rows.remove(row)
        row.deleteLater()
        self.changed.emit()

    def clear(self) -> None:
        for row in self.rows:
            row.deleteLater()
        self.rows = []
        self.changed.emit()

    def filters(self) -> list[FieldFilter]:
        return [r.filter() for r in self.rows]

    def active_count(self) -> int:
        return sum(1 for f in self.filters() if not f.needs_value or f.value.strip())
