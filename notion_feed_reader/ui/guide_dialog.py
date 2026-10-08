"""Getting started guide window (PyQt6 edition)."""
from __future__ import annotations

import re
from dataclasses import replace
from html import escape
from typing import Optional

from PyQt6.QtCore import QTimer, QUrl, Qt
from PyQt6.QtGui import QImageReader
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
        # QTextBrowser ignores most CSS: give tables spacing with HTML attributes instead.
        self._html = "\n".join(parts).replace(
            "<table>", '<table cellpadding="5" cellspacing="0" border="1" style="border-collapse: collapse;">')
        self._image_widths: dict[str, int] = {}
        self._fitted_to = 0
        self._fit_timer = QTimer(self, singleShot=True, interval=150, timeout=self._fit_images)
        self._fit_images()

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

    def _available_width(self) -> int:
        width = self.browser.viewport().width()
        return (width if width > 100 else 760) - 30  # before the window is shown: the usual width

    def _fit_images(self) -> None:
        """Lay the guide out so screenshots fit the text pane (no sideways scrolling)."""
        available = self._available_width()
        self._fitted_to = available

        def sized(m: re.Match) -> str:
            url = m.group(1)
            if url not in self._image_widths:
                self._image_widths[url] = QImageReader(QUrl(url).toLocalFile()).size().width()
            natural = self._image_widths[url]
            width = min(natural, available) if natural > 0 else available
            return f'<img width="{width}" src="{url}"'

        bar = self.browser.verticalScrollBar()
        position = bar.value() / max(1, bar.maximum())
        self.browser.setHtml(re.sub(r'<img src="([^"]+)"', sized, self._html))
        bar.setValue(int(position * bar.maximum()))

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._fit_timer.start()  # the text pane has its real width only once the window is shown

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if abs(self._available_width() - self._fitted_to) > 8:
            self._fit_timer.start()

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
