"""Note cards for the middle pane (PyQt6 edition): title, a snippet and the date, like Evernote's note list."""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QRect, QSize, Qt
from PyQt6.QtGui import QFont, QFontMetrics, QPalette
from PyQt6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from notion_feed_reader.models import Feed
from notion_feed_reader.notes import card_text
from notion_feed_reader.ui.entries_model import ENTRY_ROLE

PAD = 12


class NoteCardDelegate(QStyledItemDelegate):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.feed: Optional[Feed] = None

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        fm = QFontMetrics(option.font)
        return QSize(260, PAD * 2 + fm.height() * 4 + 6)

    def paint(self, painter, option: QStyleOptionViewItem, index) -> None:
        entry = index.data(ENTRY_ROLE)
        if entry is None or self.feed is None:
            return super().paint(painter, option, index)
        title, snippet, details = card_text(self.feed, entry)
        pal = option.palette
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        painter.save()
        rect = option.rect
        painter.fillRect(rect, pal.color(QPalette.ColorRole.Highlight) if selected else pal.color(QPalette.ColorRole.Base))
        if not selected:  # thin separator line between cards
            painter.setPen(pal.color(QPalette.ColorRole.Mid))
            painter.drawLine(rect.left() + PAD, rect.bottom(), rect.right() - PAD, rect.bottom())
        text_role = QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text
        muted = pal.color(text_role) if selected else pal.color(QPalette.ColorRole.PlaceholderText)
        inner = rect.adjusted(PAD, PAD, -PAD, -PAD)
        title_font = QFont(option.font)
        title_font.setBold(True)
        title_font.setPointSizeF(option.font.pointSizeF() * 1.08)
        fm_title = QFontMetrics(title_font)
        painter.setFont(title_font)
        painter.setPen(pal.color(text_role))
        painter.drawText(QRect(inner.left(), inner.top(), inner.width(), fm_title.height()),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         fm_title.elidedText(title, Qt.TextElideMode.ElideRight, inner.width()))
        fm = QFontMetrics(option.font)
        painter.setFont(option.font)
        top = inner.top() + fm_title.height() + 2
        if details:
            painter.setPen(pal.color(QPalette.ColorRole.Link) if not selected else muted)
            painter.drawText(QRect(inner.left(), top, inner.width(), fm.height()),
                             Qt.AlignmentFlag.AlignLeft, fm.elidedText(details, Qt.TextElideMode.ElideRight,
                                                                       inner.width()))
            top += fm.height() + 2
        if snippet:
            painter.setPen(muted)
            painter.drawText(QRect(inner.left(), top, inner.width(), inner.bottom() - top),
                             Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap, snippet)
        painter.restore()
