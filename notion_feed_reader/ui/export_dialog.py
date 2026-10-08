"""Export options."""
from __future__ import annotations

from PyQt6.QtWidgets import (
    QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QGroupBox, QRadioButton, QVBoxLayout,
)

from notion_feed_reader.export import ExportOptions


class ExportDialog(QDialog):
    def __init__(self, checked_count: int, visible_count: int, last: ExportOptions, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Export notes")

        fmt_box = QGroupBox("Format")
        self.md = QRadioButton("Markdown (.md)")
        self.html = QRadioButton("HTML (.html, standalone page)")
        self.word = QRadioButton("Word document (.docx)")
        {"html": self.html, "docx": self.word}.get(last.fmt, self.md).setChecked(True)
        fl = QVBoxLayout(fmt_box)
        fl.addWidget(self.md)
        fl.addWidget(self.html)
        fl.addWidget(self.word)

        scope_box = QGroupBox("Which notes")
        self.checked = QRadioButton(f"Ticked entries ({checked_count})")
        self.visible = QRadioButton(f"All entries currently shown ({visible_count})")
        self.checked.setEnabled(checked_count > 0)
        (self.checked if last.checked_only and checked_count else self.visible).setChecked(True)
        sl = QVBoxLayout(scope_box)
        sl.addWidget(self.checked)
        sl.addWidget(self.visible)

        layout_box = QGroupBox("Layout")
        self.single = QRadioButton("One combined document with a table of contents")
        self.many = QRadioButton("One file per note, plus an index file")
        (self.many if last.per_entry else self.single).setChecked(True)
        ll = QVBoxLayout(layout_box)
        ll.addWidget(self.single)
        ll.addWidget(self.many)
        for group in ((self.md, self.html, self.word), (self.checked, self.visible), (self.single, self.many)):
            bg = QButtonGroup(self)
            for b in group:
                bg.addButton(b)

        self.props = QCheckBox("Include database properties (version, dates, status…)")
        self.props.setChecked(last.include_properties)
        self.body = QCheckBox("Include page content (downloads each page)")
        self.body.setChecked(last.include_body)
        self.markdown = QCheckBox("Format Markdown typed into Notion (fields such as Description, and page content)")
        self.markdown.setChecked(last.interpret_markdown)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Export…")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        for w in (fmt_box, scope_box, layout_box, self.props, self.body, self.markdown, buttons):
            layout.addWidget(w)

    def options(self) -> ExportOptions:
        return ExportOptions(
            fmt="html" if self.html.isChecked() else "docx" if self.word.isChecked() else "markdown",
            per_entry=self.many.isChecked(),
            checked_only=self.checked.isChecked(),
            include_properties=self.props.isChecked(),
            include_body=self.body.isChecked(),
            interpret_markdown=self.markdown.isChecked(),
        )
