"""Getting started guide window (PyQt6 edition)."""
from __future__ import annotations

from dataclasses import replace
from html import escape
from typing import Optional

from PyQt6.QtCore import QUrl, Qt
from PyQt6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QListWidget, QSplitter, QTextBrowser, QVBoxLayout, QWidget,
)

from notion_feed_reader.export.html import blocks_to_html
from notion_feed_reader.guide import load_guide
from notion_feed_reader.models import Block


def _file_urls(blocks: list[Block]) -> list[Block]:
    """Local image paths -> file:// URLs that QTextBrowser can load."""
    out = []
    for b in blocks:
        if b.type == "image" and b.url and "://" not in b.url:
            b = replace(b, url=QUrl.fromLocalFile(b.url).toString())
        out.append(replace(b, children=_file_urls(b.children)))
    return out


class GuideDialog(QDialog):
    """Sections on the left, the guide on the right.

    With ``first_run`` it is the welcome screen and its button reads "Continue to sign in".
    """

    def __init__(self, parent=None, first_run: bool = False, css: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle("Getting started guide")
        self.resize(1080, 760)
        self.guide = load_guide()

        self.toc = QListWidget()
        for section in self.guide.sections:
            self.toc.addItem(section.title)
        self.toc.currentRowChanged.connect(self.show_section)

        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        if css:
            self.browser.document().setDefaultStyleSheet(css)
        parts = [f"<h1>{escape(self.guide.title)}</h1>"]
        for n, section in enumerate(self.guide.sections):
            parts.append(f'<a name="section{n}"></a>{blocks_to_html(_file_urls(section.blocks))}')
        self.browser.setHtml("\n".join(parts))

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(QLabel("<b>Contents</b>"))
        ll.addWidget(self.toc, 1)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(left)
        split.addWidget(self.browser)
        split.setSizes([300, 780])

        buttons = QDialogButtonBox()
        button = buttons.addButton("Continue to sign in" if first_run else "Close",
                                   QDialogButtonBox.ButtonRole.AcceptRole)
        button.setDefault(True)
        buttons.accepted.connect(self.accept)

        layout = QVBoxLayout(self)
        layout.addWidget(split, 1)
        layout.addWidget(buttons)

    def show_section(self, index: int) -> None:
        if index >= 0:
            self.browser.scrollToAnchor(f"section{index}")

    def select_section(self, title_part: str) -> Optional[int]:
        """Jump to the first section whose title contains ``title_part``."""
        for i, section in enumerate(self.guide.sections):
            if title_part.lower() in section.title.lower():
                self.toc.setCurrentRow(i)
                return i
        return None
