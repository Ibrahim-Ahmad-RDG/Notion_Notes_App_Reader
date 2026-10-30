"""Managing notes (PyQt6 edition): the Manage notes window and the dialog that sets a field on several notes."""
from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from notion_feed_reader import feed_view
from notion_feed_reader.models import Entry, Feed
from notion_feed_reader.notes import NoteError, bulk_value, choices_for, editable_fields, field_kind, notes_word

ENTRY_ROLE = Qt.ItemDataRole.UserRole
MAX_FIELD_COLUMNS = 4


class SetFieldDialog(QDialog):
    """Pick a field and the value to give it on every chosen note."""

    def __init__(self, feed: Feed, count: int, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Set a field")
        self.feed = feed
        self.field = QComboBox()
        self.field.addItems(editable_fields(feed))
        self.value_box = QHBoxLayout()
        self.value_widget: QWidget = QLineEdit()
        self.error = QLabel("")
        self.error.setWordWrap(True)
        self.error.setStyleSheet("color: #b00020;")
        self.error.setVisible(False)
        hint = QLabel(f"The same value is saved to {notes_word(count)} in Notion. Leave it empty to clear the field.")
        hint.setWordWrap(True)
        hint.setProperty("muted", True)
        form = QFormLayout()
        form.addRow("Field", self.field)
        form.addRow("New value", self.value_box)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok_btn.setText(f"Set on {notes_word(count)}")
        self.ok_btn.setProperty("primary", True)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(hint)
        layout.addWidget(self.error)
        layout.addWidget(buttons)
        self.field.currentTextChanged.connect(self._field_changed)
        self._field_changed(self.field.currentText())
        self.setMinimumWidth(420)

    def _field_changed(self, name: str) -> None:
        old = self.value_widget
        self.value_box.removeWidget(old)
        old.hide()  # at once: deleteLater waits for the event loop, and meanwhile it would cover the dialog
        old.setParent(None)
        old.deleteLater()
        kind = field_kind(self.feed, name)
        if kind == "choice":
            w = QComboBox()
            w.addItems([""] + choices_for(self.feed, name))
        elif kind == "checkbox":
            w = QComboBox()
            w.addItems(["Yes", "No"])
        else:
            w = QLineEdit()
            w.setPlaceholderText({"date": "YYYY-MM-DD", "choices": "Comma-separated, e.g. UI, API",
                                  "number": "A number"}.get(kind, ""))
        self.value_widget = w
        self.value_box.addWidget(w, 1)
        self.error.setVisible(False)

    def value(self) -> tuple[str, str]:
        w = self.value_widget
        return self.field.currentText(), (w.currentText() if isinstance(w, QComboBox) else w.text())

    def _accept(self) -> None:
        name, value = self.value()
        try:
            bulk_value(self.feed, name, value)
        except NoteError as exc:
            self.error.setText(str(exc))
            self.error.setVisible(True)
            return
        self.accept()


class ManageNotesDialog(QDialog):
    """Every note of the open database in one list: search, sort, tick, then delete, duplicate or set a field.

    The actions are the main window's (``delete``, ``duplicate``, ``set_field``), so they ask, save and
    reload in one place; the list follows the main window's feed through ``set_feed``."""

    def __init__(self, feed: Feed, parent=None, *, delete: Callable[[list[Entry]], None],
                 duplicate: Callable[[Entry], None], set_field: Callable[[list[Entry]], None],
                 reason: Callable[[], str] = lambda: "") -> None:
        super().__init__(parent)
        self.setWindowTitle("Manage notes")
        self.resize(820, 540)
        self._delete, self._duplicate, self._set_field, self._reason = delete, duplicate, set_field, reason
        self.feed: Optional[Feed] = None

        self.title = QLabel()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search notes…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.tree = QTreeWidget()
        self.tree.setRootIsDecorated(False)
        self.tree.setSortingEnabled(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.itemChanged.connect(lambda *_: self._update())
        self.tree.itemSelectionChanged.connect(self._update)
        self.count = QLabel()
        self.count.setProperty("muted", True)
        self.access = QLabel()
        self.access.setWordWrap(True)
        self.access.setProperty("muted", True)

        tick_all = QPushButton("Tick all shown")
        tick_all.clicked.connect(lambda: self._tick_shown(True))
        tick_none = QPushButton("Untick all")
        tick_none.clicked.connect(lambda: self._tick_shown(False, every=True))
        self.duplicate_btn = QPushButton("Duplicate")
        self.duplicate_btn.setToolTip("Copy the selected note into a new note, opened in the editor")
        self.duplicate_btn.clicked.connect(self._do_duplicate)
        self.set_btn = QPushButton("Set a field…")
        self.set_btn.setToolTip("Give one field the same value on every ticked note")
        self.set_btn.clicked.connect(lambda: self._set_field(self.chosen()))
        self.delete_btn = QPushButton("Delete…")
        self.delete_btn.setToolTip("Move the ticked notes to Notion's Trash")
        self.delete_btn.clicked.connect(lambda: self._delete(self.chosen()))
        close = QPushButton("Close")
        close.clicked.connect(self.close)

        top = QHBoxLayout()
        top.addWidget(self.title, 1)
        top.addWidget(self.search)
        ticks = QHBoxLayout()
        ticks.addWidget(tick_all)
        ticks.addWidget(tick_none)
        ticks.addStretch(1)
        ticks.addWidget(self.count)
        actions = QHBoxLayout()
        actions.addWidget(self.duplicate_btn)
        actions.addWidget(self.set_btn)
        actions.addWidget(self.delete_btn)
        actions.addStretch(1)
        actions.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addLayout(ticks)
        layout.addWidget(self.tree, 1)
        layout.addWidget(self.access)
        layout.addLayout(actions)
        self.set_feed(feed)

    # ---------------------------------------------------------------- contents
    def set_feed(self, feed: Feed) -> None:
        """Show ``feed``'s notes, keeping the ticks of notes that are still there."""
        kept = {e.id for e in self.chosen(ticked_only=True)} if self.feed and self.feed.id == feed.id else set()
        self.feed = feed
        self.title.setText(f"<b>{feed.title}</b>")
        names = [n for n in feed.property_names if n in editable_fields(feed)][:MAX_FIELD_COLUMNS]
        self.columns = names
        self.tree.blockSignals(True)
        self.tree.clear()
        self.tree.setHeaderLabels(["Title"] + names)
        for entry in feed.entries:
            item = QTreeWidgetItem([entry.title] + [feed_view.field_display(feed, entry, n) for n in names])
            item.setData(0, ENTRY_ROLE, entry)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(0, Qt.CheckState.Checked if entry.id in kept else Qt.CheckState.Unchecked)
            self.tree.addTopLevelItem(item)
        self.tree.blockSignals(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self._filter(self.search.text())

    def _items(self) -> list[QTreeWidgetItem]:
        return [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]

    def _filter(self, text: str) -> None:
        for item in self._items():
            entry = item.data(0, ENTRY_ROLE)
            item.setHidden(bool(text) and not feed_view.matches(self.feed, entry, text))
        self._update()

    def _tick_shown(self, on: bool, every: bool = False) -> None:
        state = Qt.CheckState.Checked if on else Qt.CheckState.Unchecked
        self.tree.blockSignals(True)
        for item in self._items():
            if every or not item.isHidden():
                item.setCheckState(0, state)
        self.tree.blockSignals(False)
        self._update()

    def chosen(self, ticked_only: bool = False) -> list[Entry]:
        """The ticked notes; with none ticked, the selected ones (so one click is enough for one note)."""
        ticked = [i.data(0, ENTRY_ROLE) for i in self._items() if i.checkState(0) == Qt.CheckState.Checked]
        if ticked or ticked_only:
            return ticked
        return [i.data(0, ENTRY_ROLE) for i in self.tree.selectedItems()]

    def _do_duplicate(self) -> None:
        chosen = self.chosen()
        if len(chosen) == 1:
            self.close()
            self._duplicate(chosen[0])

    def _update(self) -> None:
        shown = sum(not i.isHidden() for i in self._items())
        ticked = len(self.chosen(ticked_only=True))
        chosen = len(self.chosen())
        self.count.setText(f"{shown} of {len(self._items())} shown · {ticked} ticked")
        reason = self._reason()
        self.access.setText(f"🔒 {reason}" if reason else
                            "Tick notes (or select them) and choose an action. Deleted notes go to Notion's "
                            "Trash, where you can restore them.")
        can = not reason
        self.duplicate_btn.setEnabled(can and chosen == 1)
        self.set_btn.setEnabled(can and chosen > 0 and bool(self.columns or editable_fields(self.feed)))
        self.delete_btn.setEnabled(can and chosen > 0)
        self.set_btn.setText(f"Set a field on {notes_word(chosen)}…" if chosen else "Set a field…")
        self.delete_btn.setText(f"Delete {notes_word(chosen)}…" if chosen else "Delete…")

    def refresh_access(self) -> None:
        self._update()
