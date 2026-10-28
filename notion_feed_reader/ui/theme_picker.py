"""Theme cards for Settings → Appearance (PyQt6 edition): a small picture of the app in each theme."""
from __future__ import annotations

from PyQt6.QtCore import QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QAbstractButton, QGridLayout, QWidget

from notion_feed_reader import themes
from notion_feed_reader.themes import Theme


def paint_preview(p: QPainter, r: QRectF, t: Theme, right: Theme | None = None) -> None:
    """Sidebar, note list with a selected card, and a page with text and an accent button.
    With ``right``, the page's right half shows that theme (System: light and dark)."""
    clip = QPainterPath()
    clip.addRoundedRect(r, 6, 6)
    p.save()
    p.setClipPath(clip)
    side_w, list_w = r.width() * 0.22, r.width() * 0.3
    p.fillRect(QRectF(r.left(), r.top(), side_w, r.height()), QColor(t.side_bg))
    lst = QRectF(r.left() + side_w, r.top(), list_w, r.height())
    p.fillRect(lst, QColor(t.list_bg))
    page = QRectF(lst.right(), r.top(), r.right() - lst.right(), r.height())
    p.fillRect(page, QColor(t.surface))
    if right is not None:
        p.fillRect(QRectF(page.center().x(), page.top(), page.width() / 2, page.height()), QColor(right.surface))
    p.setPen(QPen(QColor(t.border), 1))
    p.drawLine(lst.topRight(), lst.bottomRight())
    p.setPen(Qt.PenStyle.NoPen)
    # sidebar items, a card, a line under it
    p.setBrush(QColor(t.side_muted))
    for i in range(3):
        p.drawRoundedRect(QRectF(r.left() + 5, r.top() + 8 + i * 9, side_w - 12, 3), 1.5, 1.5)
    p.setBrush(QColor(t.surface))
    p.setPen(QPen(QColor(t.accent), 1))
    p.drawRoundedRect(QRectF(lst.left() + 5, lst.top() + 6, lst.width() - 10, 15), 3, 3)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(t.muted))
    p.drawRoundedRect(QRectF(lst.left() + 5, lst.top() + 27, lst.width() * 0.6, 4), 2, 2)
    # page text and the accent button
    ink = QColor(t.text) if right is None else QColor(t.muted)
    p.setBrush(ink)
    p.drawRoundedRect(QRectF(page.left() + 7, page.top() + 8, page.width() * 0.7, 5), 2, 2)
    ink.setAlphaF(0.5)
    p.setBrush(ink)
    p.drawRoundedRect(QRectF(page.left() + 7, page.top() + 18, page.width() * 0.5, 4), 2, 2)
    p.setBrush(QColor(t.accent))
    p.drawRoundedRect(QRectF(page.left() + 7, r.bottom() - 14, page.width() * 0.34, 8), 3, 3)
    p.restore()
    p.setPen(QPen(QColor(t.border if t.dark else "#e3e6ea"), 1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(r, 6, 6)


class ThemeCard(QAbstractButton):
    def __init__(self, key: str, label: str, parent=None) -> None:
        super().__init__(parent)
        self.key, self.label = key, label
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(label)
        self.setAccessibleName(f"{label} theme")
        self.ui: Theme = themes.EVERNOTE  # the dialog's own theme, for the frame and the label

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(140, 104)

    def paintEvent(self, _event) -> None:  # noqa: N802
        t = self.ui
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        frame = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        selected = self.isChecked()
        p.setPen(QPen(QColor(t.accent if selected else (t.strong_border if self.underMouse() else t.border)),
                      2 if selected else 1))
        p.setBrush(QColor(t.surface))
        p.drawRoundedRect(frame, 10, 10)
        preview = QRectF(frame.left() + 8, frame.top() + 8, frame.width() - 16, frame.height() - 40)
        if self.key == themes.SYSTEM:
            paint_preview(p, preview, themes.EVERNOTE, right=themes.DARK)
        else:
            paint_preview(p, preview, themes.THEMES[self.key])
        font = QFont(self.font())
        font.setWeight(QFont.Weight.Medium)
        p.setFont(font)
        p.setPen(QColor(t.text))
        text_rect = QRectF(frame.left() + 10, preview.bottom() + 6, frame.width() - 40, 22)
        name = "System" if self.key == themes.SYSTEM else self.label
        p.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, int(text_rect.width())))
        if selected:  # a filled check mark in the accent colour
            c = QRectF(frame.right() - 26, text_rect.center().y() - 8, 16, 16)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t.accent))
            p.drawEllipse(c)
            pen = QPen(QColor(t.accent_text), 1.8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            path = QPainterPath()
            path.moveTo(c.left() + 4.5, c.center().y())
            path.lineTo(c.left() + 7, c.center().y() + 2.5)
            path.lineTo(c.right() - 4, c.top() + 5)
            p.drawPath(path)
        p.end()


class ThemePicker(QWidget):
    """A grid of theme cards; ``picked`` carries the theme key."""

    picked = pyqtSignal(str)

    def __init__(self, parent=None, columns: int = 4) -> None:
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(12)
        self.cards: dict[str, ThemeCard] = {}
        # System first, then the default look, then the rest.
        order = sorted(themes.CHOICES, key=lambda c: {themes.SYSTEM: 0, themes.EVERNOTE.key: 1}.get(c[0], 2))
        for n, (key, label) in enumerate(order):
            card = ThemeCard(key, label.replace(" (follow Windows)", ""))
            card.clicked.connect(lambda _=False, k=key: self.picked.emit(k))
            grid.addWidget(card, n // columns, n % columns)
            self.cards[key] = card

    def select(self, key: str) -> None:
        if key in self.cards:
            self.cards[key].setChecked(True)

    def set_ui_theme(self, t: Theme) -> None:
        for card in self.cards.values():
            card.ui = t
            card.update()
