"""Note cards for the middle pane (PyQt6 edition): title, a snippet, the date and a coloured status label.

The selected card is a white rounded card with an accent outline on the grey note list.
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QRect, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from notion_feed_reader import themes
from notion_feed_reader.models import Feed
from notion_feed_reader.notes import card_parts
from notion_feed_reader.themes import Theme
from notion_feed_reader.ui.entries_model import ENTRY_ROLE

MARGIN = 6   # around each card
PAD = 14     # inside a card
RADIUS = 10


class NoteCardDelegate(QStyledItemDelegate):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.feed: Optional[Feed] = None
        self.theme: Theme = themes.EVERNOTE

    @staticmethod
    def _fonts(base: QFont) -> tuple[QFont, QFont, QFont]:
        title = QFont(base)
        title.setWeight(QFont.Weight.DemiBold)
        title.setPointSizeF(base.pointSizeF() * 1.12)
        small = QFont(base)
        small.setPointSizeF(base.pointSizeF() * 0.9)
        return title, base, small

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        title, body, small = self._fonts(option.font)
        h = QFontMetrics(title).height() + 4 + QFontMetrics(body).lineSpacing() * 2 + 6 + QFontMetrics(small).height() + 6
        return QSize(260, h + PAD * 2 + MARGIN)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        entry = index.data(ENTRY_ROLE)
        if entry is None or self.feed is None:
            return super().paint(painter, option, index)
        t = self.theme
        title, snippet, date, status = card_parts(self.feed, entry)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(option.rect, QColor(t.list_bg))
        card = QRectF(option.rect.adjusted(MARGIN, MARGIN // 2, -MARGIN, -(MARGIN - MARGIN // 2)))
        card = card.adjusted(0.5, 0.5, -0.5, -0.5)
        if selected:
            painter.setPen(QPen(QColor(themes.mix(t.accent, t.surface, 0.45)), 1.2))
            painter.setBrush(QColor(t.surface))
            painter.drawRoundedRect(card, RADIUS, RADIUS)
        elif hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(themes.mix(t.text, t.list_bg, 0.05)))
            painter.drawRoundedRect(card, RADIUS, RADIUS)

        f_title, f_body, f_small = self._fonts(option.font)
        inner = card.toRect().adjusted(PAD, PAD - 2, -PAD, -PAD + 2)
        fm_title, fm_body, fm_small = QFontMetrics(f_title), QFontMetrics(f_body), QFontMetrics(f_small)
        painter.setFont(f_title)
        painter.setPen(QColor(t.text))
        painter.drawText(QRect(inner.left(), inner.top(), inner.width(), fm_title.height()),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         fm_title.elidedText(title, Qt.TextElideMode.ElideRight, inner.width()))
        top = inner.top() + fm_title.height() + 4
        if snippet:
            painter.setFont(f_body)
            painter.setPen(QColor(themes.mix(t.text, t.muted, 0.35)))
            lines = _two_lines(snippet, fm_body, inner.width())
            for line in lines:
                painter.drawText(QRect(inner.left(), top, inner.width(), fm_body.height()),
                                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, line)
                top += fm_body.lineSpacing()
        bottom = inner.bottom() - fm_small.height() - 2
        x = inner.left()
        painter.setFont(f_small)
        if date:
            painter.setPen(QColor(t.muted))
            w = fm_small.horizontalAdvance(date)
            painter.drawText(QRect(x, bottom, w + 2, fm_small.height() + 4), Qt.AlignmentFlag.AlignVCenter, date)
            x += w + 10
        if status:
            bg, fg = themes.status_colours(t, status)
            text = fm_small.elidedText(status, Qt.TextElideMode.ElideRight, max(20, inner.right() - x - 16))
            pill = QRectF(x, bottom, fm_small.horizontalAdvance(text) + 16, fm_small.height() + 4)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(bg))
            painter.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
            painter.setPen(QColor(fg))
            painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()


def _two_lines(text: str, fm: QFontMetrics, width: int) -> list[str]:
    """Word-wrap ``text`` into at most two lines, the second ending in … when cut."""
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and fm.horizontalAdvance(trial) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    if len(lines) > 2:
        lines = [lines[0], " ".join(lines[1:])]
    return [fm.elidedText(l, Qt.TextElideMode.ElideRight, width) for l in lines]
