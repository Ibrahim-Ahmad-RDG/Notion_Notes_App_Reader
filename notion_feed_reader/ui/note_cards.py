"""Note cards for the middle pane (PyQt6 edition): a bold title, a snippet, then the date and field labels.

A tick box in each card's top-right corner ticks the note for exporting (as the table's tick column does);
clicking it does not open the note.

Each card is as tall as its contents at the list's current width: the title wraps onto a second line and
the labels flow onto more rows when the pane is narrow (a 14-inch laptop), instead of being squashed.
The selected card is a white rounded card with an accent outline on the grey note list.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from PyQt6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem, QWidget

from notion_feed_reader import themes
from notion_feed_reader.models import Entry, Feed
from notion_feed_reader.notes import CardSpacing, card_labels, card_parts, card_spacing, flow_rows, wrap_words
from notion_feed_reader.themes import Theme
from notion_feed_reader.ui.entries_model import ENTRY_ROLE

TITLE_LINES = 2
SNIPPET_LINES = 2
MIN_WIDTH = 160


@dataclass
class CardLayout:
    title: list[str]
    snippet: list[str]
    labels: list[tuple[str, str, int]]  # (kind, text, width)
    rows: list[list[int]]
    height: int


class NoteCardDelegate(QStyledItemDelegate):
    def __init__(self, parent=None, view: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.feed: Optional[Feed] = None
        self.theme: Theme = themes.EVERNOTE
        self.view = view  # the list, whose width the cards follow

    @staticmethod
    def _fonts(base: QFont) -> tuple[QFont, QFont, QFont]:
        title = QFont(base)
        title.setWeight(QFont.Weight.Bold)
        title.setPointSizeF(base.pointSizeF() * 1.12)
        small = QFont(base)
        small.setPointSizeF(base.pointSizeF() * 0.9)
        return title, base, small

    def spacing(self, option) -> tuple[CardSpacing, int]:
        """The spacing for the list's current width and text size, and the width inside a card's padding."""
        width = option.rect.width()
        if self.view is not None and hasattr(self.view, "viewport"):
            width = self.view.viewport().width()
        width = max(MIN_WIDTH, width)
        sp = card_spacing(width, QFontMetrics(option.font).lineSpacing())
        return sp, width - 2 * sp.margin - 2 * sp.pad

    def _box_size(self, base: QFont) -> int:
        return QFontMetrics(self._fonts(base)[2]).height() + 2

    def tick_rect(self, option) -> QRect:
        """Where a card's tick box is (top right, level with the first line of the title)."""
        sp, _inner = self.spacing(option)
        m = sp.margin
        card = option.rect.adjusted(m, m // 2, -m, -(m - m // 2))
        size = self._box_size(option.font)
        title_h = QFontMetrics(self._fonts(option.font)[0]).height()
        return QRect(card.right() - sp.pad - size, card.top() + sp.pad - 2 + (title_h - size) // 2, size, size)

    def layout(self, entry: Entry, base: QFont, inner: int, sp: CardSpacing) -> CardLayout:
        """Where everything goes on one card ``inner`` pixels wide (inside the padding)."""
        f_title, f_body, f_small = self._fonts(base)
        fm_title, fm_body, fm_small = QFontMetrics(f_title), QFontMetrics(f_body), QFontMetrics(f_small)
        title, snippet, date, status = card_parts(self.feed, entry)
        title_width = inner - self._box_size(base) - sp.gap  # the tick box sits beside the title
        title_lines = wrap_words(title, fm_title.horizontalAdvance, title_width, TITLE_LINES) or ["Untitled"]
        snippet_lines = wrap_words(snippet, fm_body.horizontalAdvance, inner, SNIPPET_LINES) if snippet else []
        labels = []
        for kind, text in card_labels(self.feed, entry, date, status):
            pad = 0 if kind == "date" else 16
            text = fm_small.elidedText(text, Qt.TextElideMode.ElideRight, max(20, inner - pad))
            labels.append((kind, text, fm_small.horizontalAdvance(text) + pad))
        rows = flow_rows([w for _k, _t, w in labels], inner, sp.label_gap)
        label_h = fm_small.height() + 4
        h = fm_title.lineSpacing() * len(title_lines)
        if snippet_lines:
            h += sp.gap + fm_body.lineSpacing() * len(snippet_lines)
        if rows:
            h += sp.gap + 2 + len(rows) * label_h + (len(rows) - 1) * sp.label_gap // 2
        return CardLayout(title_lines, snippet_lines, labels, rows, h + sp.pad * 2 + sp.margin)

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        entry = index.data(ENTRY_ROLE)
        if entry is None or self.feed is None:
            return super().sizeHint(option, index)
        sp, inner = self.spacing(option)
        return QSize(inner + 2 * (sp.margin + sp.pad), self.layout(entry, option.font, inner, sp).height)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        entry = index.data(ENTRY_ROLE)
        if entry is None or self.feed is None:
            return super().paint(painter, option, index)
        t = self.theme
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(option.rect, QColor(t.list_bg))
        sp, _inner = self.spacing(option)
        m, radius = sp.margin, sp.radius
        card = QRectF(option.rect.adjusted(m, m // 2, -m, -(m - m // 2)))
        card = card.adjusted(0.5, 0.5, -0.5, -0.5)
        if selected:
            painter.setPen(QPen(QColor(themes.mix(t.accent, t.surface, 0.45)), 1.2))
            painter.setBrush(QColor(t.surface))
            painter.drawRoundedRect(card, radius, radius)
        elif hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(themes.mix(t.text, t.list_bg, 0.05)))
            painter.drawRoundedRect(card, radius, radius)

        f_title, f_body, f_small = self._fonts(option.font)
        fm_title, fm_body, fm_small = QFontMetrics(f_title), QFontMetrics(f_body), QFontMetrics(f_small)
        inner = card.toRect().adjusted(sp.pad, sp.pad - 2, -sp.pad, -sp.pad + 2)
        lay = self.layout(entry, option.font, inner.width(), sp)
        top = inner.top()
        self._paint_tick(painter, self.tick_rect(option),
                         index.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Checked, hovered or selected)
        painter.setFont(f_title)
        painter.setPen(QColor(t.text))
        for line in lay.title:
            painter.drawText(QRect(inner.left(), top, inner.width(), fm_title.height()),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, line)
            top += fm_title.lineSpacing()
        if lay.snippet:
            top += sp.gap
            painter.setFont(f_body)
            painter.setPen(QColor(themes.mix(t.text, t.muted, 0.35)))
            for line in lay.snippet:
                painter.drawText(QRect(inner.left(), top, inner.width(), fm_body.height()),
                                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, line)
                top += fm_body.lineSpacing()
        if lay.rows:
            top += sp.gap + 2
            painter.setFont(f_small)
            label_h = fm_small.height() + 4
            for row in lay.rows:
                x = inner.left()
                for i in row:
                    kind, text, w = lay.labels[i]
                    if kind == "date":
                        painter.setPen(QColor(t.muted))
                        painter.drawText(QRect(x, top, w + 2, label_h), Qt.AlignmentFlag.AlignVCenter, text)
                    else:
                        bg, fg = _label_colours(t, kind, text)
                        pill = QRectF(x, top, w, label_h)
                        painter.setPen(Qt.PenStyle.NoPen)
                        painter.setBrush(QColor(bg))
                        painter.drawRoundedRect(pill, label_h / 2, label_h / 2)
                        painter.setPen(QColor(fg))
                        painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, text)
                    x += w + sp.label_gap
                top += label_h + sp.label_gap // 2
        painter.restore()

    def _paint_tick(self, painter: QPainter, box: QRect, ticked: bool, active: bool) -> None:
        """A rounded tick box: filled with the accent and a white tick when ticked; faint until hovered."""
        t = self.theme
        r = QRectF(box).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = r.height() / 4
        if ticked:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(t.accent))
            painter.drawRoundedRect(r, radius, radius)
            path = QPainterPath(QPointF(r.left() + r.width() * 0.24, r.top() + r.height() * 0.52))
            path.lineTo(QPointF(r.left() + r.width() * 0.43, r.top() + r.height() * 0.70))
            path.lineTo(QPointF(r.left() + r.width() * 0.77, r.top() + r.height() * 0.32))
            pen = QPen(QColor(t.accent_text),
                       max(1.5, r.height() / 8))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
        else:
            painter.setPen(QPen(QColor(themes.mix(t.text, t.surface, 0.45 if active else 0.25)), 1.2))
            painter.setBrush(QColor(t.surface))
            painter.drawRoundedRect(r, radius, radius)

    def editorEvent(self, event, model, option, index) -> bool:  # noqa: N802
        """A click on the tick box ticks or unticks the note, without opening it."""
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease,
                            QEvent.Type.MouseButtonDblClick) and event.button() == Qt.MouseButton.LeftButton:
            if self.tick_rect(option).adjusted(-4, -4, 4, 4).contains(event.position().toPoint()):
                if event.type() == QEvent.Type.MouseButtonRelease:
                    ticked = index.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Checked
                    model.setData(index, (Qt.CheckState.Unchecked if ticked else Qt.CheckState.Checked).value,
                                  Qt.ItemDataRole.CheckStateRole)
                return True
        return super().editorEvent(event, model, option, index)


def _label_colours(t: Theme, kind: str, text: str) -> tuple[str, str]:
    """A status gets its status colour; other field values a quiet grey label."""
    if kind == "status":
        return themes.status_colours(t, text)
    return themes.mix(t.text, t.surface, 0.08), themes.mix(t.text, t.muted, 0.3)
