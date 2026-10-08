"""Hover previews for item views (notes table, workspace tree)."""
from __future__ import annotations

from typing import Callable, Hashable, Optional

from PyQt6.QtCore import QEvent, QModelIndex, QObject, QPoint, QTimer, Qt
from PyQt6.QtGui import QCursor, QGuiApplication
from PyQt6.QtWidgets import QAbstractItemView, QApplication, QFrame, QTextBrowser, QVBoxLayout, QWidget

from notion_feed_reader.export.html import PREVIEW_CSS

KeyFn = Callable[[QAbstractItemView, QModelIndex], Optional[Hashable]]
ContentFn = Callable[[Hashable], str]


class HoverPopup(QFrame):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("hoverPopup")
        self.setStyleSheet("#hoverPopup { border: 1px solid palette(mid); background: palette(base); }")
        self.browser = QTextBrowser(self)
        self.browser.setOpenExternalLinks(True)
        self.browser.setFrameShape(QFrame.Shape.NoFrame)
        self.browser.document().setDefaultStyleSheet(PREVIEW_CSS)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(self.browser)
        self.resize(540, 400)
        self.key: Optional[Hashable] = None
        self.on_leave: Callable[[], None] = lambda: None

    def show_at(self, key: Hashable, html: str, pos: QPoint) -> None:
        self.key = key
        self.browser.setHtml(html)
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x, y = pos.x() + 18, pos.y() + 14
        if x + self.width() > area.right():
            x = max(area.left(), pos.x() - self.width() - 12)
        if y + self.height() > area.bottom():
            y = max(area.top(), area.bottom() - self.height())
        self.move(x, y)
        self.show()

    def set_css(self, css: str) -> None:
        self.browser.document().setDefaultStyleSheet(css)

    def update_html(self, html: str) -> None:
        bar = self.browser.verticalScrollBar()
        offset = bar.value()
        self.browser.setHtml(html)
        bar.setValue(offset)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.on_leave()
        super().leaveEvent(event)


class HoverController(QObject):
    """Shows a HoverPopup for items of the watched views after a short delay."""

    def __init__(self, parent: QWidget, key_fn: KeyFn, content_fn: ContentFn, delay_ms: int = 600) -> None:
        super().__init__(parent)
        self.key_fn, self.content_fn = key_fn, content_fn
        self.enabled = True
        self.popup = HoverPopup(parent)
        self.popup.on_leave = self._schedule_hide
        self._views: dict[QObject, QAbstractItemView] = {}
        self._pending: Optional[Hashable] = None
        self._show_timer = QTimer(self, singleShot=True, interval=delay_ms, timeout=self._show_pending)
        self._hide_timer = QTimer(self, singleShot=True, interval=300, timeout=self._hide_if_away)

    def watch(self, view: QAbstractItemView) -> None:
        view.viewport().setMouseTracking(True)
        view.viewport().installEventFilter(self)
        self._views[view.viewport()] = view

    def set_delay(self, ms: int) -> None:
        self._show_timer.setInterval(ms)

    def refresh(self, key: Hashable) -> None:
        """Re-render the popup if it is showing ``key`` (e.g. after its content loaded)."""
        if self.popup.isVisible() and self.popup.key == key:
            self.popup.update_html(self.content_fn(key))

    def hide(self) -> None:
        self._show_timer.stop()
        self._pending = None
        self.popup.hide()
        self.popup.key = None

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        view = self._views.get(obj)
        if view is None or not self.enabled:
            return False
        etype = event.type()
        if etype == QEvent.Type.MouseMove:
            key = self.key_fn(view, view.indexAt(event.position().toPoint()))
            if key is None:
                self._show_timer.stop()
                self._pending = None
                self._schedule_hide()
            elif key != self.popup.key or not self.popup.isVisible():
                if key != self._pending:
                    self._pending = key
                    self._show_timer.start()
                self._hide_timer.stop()
            else:
                self._hide_timer.stop()
        elif etype == QEvent.Type.Leave:
            self._show_timer.stop()
            self._pending = None
            self._schedule_hide()
        elif etype in (QEvent.Type.MouseButtonPress, QEvent.Type.Wheel, QEvent.Type.KeyPress):
            self.hide()
        elif etype == QEvent.Type.ToolTip:
            return True  # the hover preview replaces plain tooltips
        return False

    def _show_pending(self) -> None:
        if self._pending is None:
            return
        key = self._pending
        self._pending = None
        self.popup.show_at(key, self.content_fn(key), QCursor.pos())

    def _schedule_hide(self) -> None:
        if self.popup.isVisible():
            self._hide_timer.start()

    def _hide_if_away(self) -> None:
        if QApplication.activePopupWidget() is not None:  # e.g. the popup's right-click menu is open
            self._hide_timer.start()
            return
        if not self.popup.underMouse() and not self.popup.geometry().contains(QCursor.pos()):
            self.popup.hide()
            self.popup.key = None
