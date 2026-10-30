"""The note editor panel (PyQt6 edition): title, fields, formatting toolbar and the note text.

Shown in the right-hand pane in place of the note when you add or edit a note. ``save_requested``
carries a NoteDraft; the main window sends it to Notion and calls ``saved`` or ``failed``.
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QToolButton, QVBoxLayout, QWidget)

from notion_feed_reader.models import Entry, Feed
from notion_feed_reader.notes import (BLOCK_NAMES, NoteDraft, choices_for, copy_draft, draft_from_entry,
                                      editable_fields, field_kind, keep_image_captions, unsupported_blocks)
from notion_feed_reader.ui.rich_editor import FORMAT_ACTIONS, BLOCK_ACTIONS, TOOLBAR, RichNoteEdit


class NoteEditorPanel(QWidget):
    save_requested = pyqtSignal(object)   # NoteDraft
    cancelled = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.feed: Optional[Feed] = None
        self.entry: Optional[Entry] = None  # None: a new note
        self.field_widgets: dict[str, QWidget] = {}
        self._loading = False
        self.dirty = False

        self.context = QLabel()
        self.context.setObjectName("editorContext")
        self.save_btn = QPushButton("Save to Notion")
        self.save_btn.setDefault(True)
        self.save_btn.setProperty("primary", True)
        self.save_btn.clicked.connect(self._save)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.cancelled.emit)
        self.unsaved = QLabel("●  Unsaved changes")
        self.unsaved.setVisible(False)
        footer = QWidget()
        footer.setObjectName("editorFooter")
        footer.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        foot = QHBoxLayout(footer)
        foot.setContentsMargins(24, 10, 16, 10)
        foot.addWidget(self.unsaved)
        foot.addStretch(1)
        foot.addWidget(self.cancel_btn)
        foot.addWidget(self.save_btn)

        self.title = QLineEdit()
        self.title.setPlaceholderText("Title")
        font = QFont(self.title.font())
        font.setPointSizeF(font.pointSizeF() * 2.0)
        font.setBold(True)
        self.title.setFont(font)
        self.title.setFrame(False)
        self.title.setProperty("flat", True)
        self.title.textChanged.connect(self._changed)

        self.fields_btn = QToolButton()
        self.fields_btn.setCheckable(True)
        self.fields_btn.setChecked(True)
        self.fields_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.fields_btn.setArrowType(Qt.ArrowType.DownArrow)
        self.fields_btn.setText("Fields")
        self.fields_btn.setAutoRaise(True)
        self.fields_box = QWidget()
        self.fields_form = QFormLayout(self.fields_box)
        self.fields_form.setContentsMargins(4, 0, 4, 4)
        self.fields_btn.toggled.connect(self._toggle_fields)

        self.text = RichNoteEdit()
        self.text.modified.connect(self._changed)
        bar = QHBoxLayout()
        bar.setSpacing(2)
        labels = {k: label for k, label, _ in FORMAT_ACTIONS + BLOCK_ACTIONS if k}
        self.toolbar_buttons: dict[str, QToolButton] = {}
        for key, symbol in TOOLBAR:
            if not key:
                bar.addSpacing(10)
                continue
            b = QToolButton()
            b.setText(symbol)
            b.setAutoRaise(True)
            b.setToolTip(labels.get(key, key) + _shortcut_hint(key))
            b.clicked.connect(lambda _=False, k=key: self.text.apply(k))
            if key in ("bold", "italic", "strike"):
                f = QFont(b.font())
                f.setBold(key == "bold")
                f.setItalic(key == "italic")
                f.setStrikeOut(key == "strike")
                b.setFont(f)
            bar.addWidget(b)
            self.toolbar_buttons[key] = b
        bar.addStretch(1)

        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.banner.setVisible(False)
        self.banner.setStyleSheet("QLabel { padding: 6px; border-radius: 4px; background: palette(alternate-base); }")

        self.setObjectName("noteEditor")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        toolbar = QWidget()
        toolbar.setObjectName("editorToolbar")
        toolbar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bar.setContentsMargins(16, 6, 16, 6)
        toolbar.setLayout(bar)
        body = QVBoxLayout()
        body.setContentsMargins(28, 12, 28, 0)
        body.setSpacing(8)
        body.addWidget(self.context)
        body.addWidget(self.title)
        body.addWidget(self.fields_btn)
        body.addWidget(self.fields_box)
        body.addWidget(self.banner)
        body.addWidget(self.text, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(toolbar)
        layout.addLayout(body, 1)
        layout.addWidget(footer)
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self._save)
        QShortcut(QKeySequence("Escape"), self, activated=self.cancelled.emit)

    # ----------------------------------------------------------------- setup
    def start_new(self, feed: Feed) -> None:
        self._start(feed, None, NoteDraft("", {}, ""))
        self.context.setText(f"<b>New note</b> in {feed.title}")
        self.title.setFocus()

    def start_edit(self, feed: Feed, entry: Entry) -> None:
        draft = draft_from_entry(feed, entry)
        self._start(feed, entry, draft)
        self.context.setText(f"<b>Editing</b> in {feed.title}")
        if not draft.content_editable:
            kinds = ", ".join(BLOCK_NAMES.get(k, k) for k in unsupported_blocks(entry.blocks))
            self.banner.setText(f"This note's page contains {kinds}, which the editor cannot keep. You can change "
                                "its title and fields here; edit its page content in Notion.")
            self.banner.setVisible(True)
        self.text.setFocus()

    def start_copy(self, feed: Feed, entry: Entry) -> None:
        """A new note holding a copy of ``entry`` (fields and page content), saved as a new note."""
        draft = copy_draft(feed, entry)
        self._start(feed, None, draft, blocks=entry.blocks if draft.content_editable else None)
        self.context.setText(f"<b>Copy of a note</b> in {feed.title}")
        if not draft.content_editable:
            kinds = ", ".join(BLOCK_NAMES.get(k, k) for k in unsupported_blocks(entry.blocks))
            self.banner.setText(f"The original's page contains {kinds}, which cannot be copied here: the copy "
                                "gets its title and fields, and you can write new page content.")
            self.banner.setVisible(True)
        self.dirty = True  # a copy is unsaved until you press Save
        self.title.setFocus()
        self.title.selectAll()

    def _start(self, feed: Feed, entry: Optional[Entry], draft: NoteDraft,
               blocks: Optional[list] = None) -> None:
        self._loading = True
        self.feed, self.entry = feed, entry
        self.title.setText(draft.title)
        self._build_fields(feed, draft)
        self.banner.setVisible(False)
        copying = entry is None and blocks is not None
        self.original_blocks = entry.blocks if entry is not None else blocks  # picture captions
        editable = draft.content_editable or entry is None  # a new note (or copy) can always get content
        self.text.setReadOnly(not editable)
        for b in self.toolbar_buttons.values():
            b.setEnabled(editable)
        if entry is not None and draft.content_editable:
            self.text.set_blocks(entry.blocks or [])
        elif copying:
            self.text.set_blocks(blocks)
        else:
            self.text.clear()
        self.content_editable = editable
        self.set_busy(False)
        self._loading = False
        self.dirty = False
        self.unsaved.setVisible(False)

    def _build_fields(self, feed: Feed, draft: NoteDraft) -> None:
        while self.fields_form.rowCount():
            self.fields_form.removeRow(0)
        self.field_widgets.clear()
        names = editable_fields(feed) if feed.kind == "database" else []
        for name in names:
            kind, value = field_kind(feed, name), draft.fields.get(name, "")
            if kind == "choice":
                w = QComboBox()
                w.addItems([""] + choices_for(feed, name))
                w.setCurrentText(value)
                w.currentTextChanged.connect(self._changed)
            elif kind == "checkbox":
                w = QCheckBox()
                w.setChecked(value == "Yes")
                w.toggled.connect(self._changed)
            else:
                w = QLineEdit(value)
                w.textChanged.connect(self._changed)
                if kind == "date":
                    w.setPlaceholderText("YYYY-MM-DD")
                elif kind == "choices":
                    options = choices_for(feed, name)
                    w.setPlaceholderText("Comma-separated: " + ", ".join(options[:6]) if options else "")
                    w.setToolTip("Options: " + ", ".join(options) if options else "")
            self.fields_form.addRow(name, w)
            self.field_widgets[name] = w
        self.fields_btn.setVisible(bool(names))
        self.fields_box.setVisible(bool(names) and self.fields_btn.isChecked())

    # --------------------------------------------------------------- state
    def draft(self) -> NoteDraft:
        fields = {}
        for name, w in self.field_widgets.items():
            if isinstance(w, QComboBox):
                fields[name] = w.currentText()
            elif isinstance(w, QCheckBox):
                fields[name] = "Yes" if w.isChecked() else "No"
            else:
                fields[name] = w.text()
        return NoteDraft(self.title.text(), fields, "", content_editable=self.content_editable,
                         prepared_blocks=keep_image_captions(self.text.blocks(), self.original_blocks)
                         if self.content_editable else [])

    def set_busy(self, busy: bool) -> None:
        self.save_btn.setEnabled(not busy)
        self.save_btn.setText("Saving…" if busy else "Save to Notion")
        self.cancel_btn.setEnabled(not busy)

    def _changed(self, *_args) -> None:
        if not self._loading:
            self.dirty = True
            self.unsaved.setVisible(True)

    def _toggle_fields(self, on: bool) -> None:
        self.fields_btn.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        self.fields_box.setVisible(on)

    def _save(self) -> None:
        if self.save_btn.isEnabled():  # (Ctrl+S only reaches a visible panel)
            self.save_requested.emit(self.draft())


def _shortcut_hint(key: str) -> str:
    shortcut = next((s for k, _, s in FORMAT_ACTIONS + BLOCK_ACTIONS if k == key and s), "")
    return f" ({shortcut})" if shortcut else ""
