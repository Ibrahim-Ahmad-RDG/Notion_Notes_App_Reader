"""Export options."""
from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtWidgets import (
    QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QGroupBox, QRadioButton, QVBoxLayout,
)


@dataclass
class ExportOptions:
    fmt: str = "markdown"          # "markdown" | "html"
    per_entry: bool = False        # one file per release note + index
    checked_only: bool = True      # checked entries vs. every entry currently shown
    include_properties: bool = True
    include_body: bool = True


class ExportDialog(QDialog):
    def __init__(self, checked_count: int, visible_count: int, last: ExportOptions, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Export release notes")

        fmt_box = QGroupBox("Format")
        self.md = QRadioButton("Markdown (.md)")
        self.html = QRadioButton("HTML (.html, standalone page)")
        (self.html if last.fmt == "html" else self.md).setChecked(True)
        fl = QVBoxLayout(fmt_box)
        fl.addWidget(self.md)
        fl.addWidget(self.html)

        scope_box = QGroupBox("Which release notes")
        self.checked = QRadioButton(f"Ticked entries ({checked_count})")
        self.visible = QRadioButton(f"All entries currently shown ({visible_count})")
        self.checked.setEnabled(checked_count > 0)
        (self.checked if last.checked_only and checked_count else self.visible).setChecked(True)
        sl = QVBoxLayout(scope_box)
        sl.addWidget(self.checked)
        sl.addWidget(self.visible)

        layout_box = QGroupBox("Layout")
        self.single = QRadioButton("One combined document with a table of contents")
        self.many = QRadioButton("One file per release note, plus an index file")
        (self.many if last.per_entry else self.single).setChecked(True)
        ll = QVBoxLayout(layout_box)
        ll.addWidget(self.single)
        ll.addWidget(self.many)
        for group in ((self.md, self.html), (self.checked, self.visible), (self.single, self.many)):
            bg = QButtonGroup(self)
            for b in group:
                bg.addButton(b)

        self.props = QCheckBox("Include database properties (version, dates, status…)")
        self.props.setChecked(last.include_properties)
        self.body = QCheckBox("Include page content (downloads each page)")
        self.body.setChecked(last.include_body)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Export…")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        for w in (fmt_box, scope_box, layout_box, self.props, self.body, buttons):
            layout.addWidget(w)

    def options(self) -> ExportOptions:
        return ExportOptions(
            fmt="html" if self.html.isChecked() else "markdown",
            per_entry=self.many.isChecked(),
            checked_only=self.checked.isChecked(),
            include_properties=self.props.isChecked(),
            include_body=self.body.isChecked(),
        )
