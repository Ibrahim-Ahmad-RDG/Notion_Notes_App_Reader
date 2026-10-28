"""Line icons for the PyQt6 edition, rendered from notion_feed_reader.icon_shapes in a theme colour."""
from __future__ import annotations

from functools import lru_cache

from PyQt6.QtCore import QByteArray, QRectF, Qt
from PyQt6.QtGui import QGuiApplication, QIcon, QImage, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

from notion_feed_reader import icon_shapes


@lru_cache(maxsize=512)
def pixmap(name: str, colour: str, size: int = 16) -> QPixmap:
    """Icon ``name`` drawn at ``size`` logical pixels, sharp on high-DPI screens."""
    app = QGuiApplication.instance()
    ratio = app.devicePixelRatio() if app else 1.0
    px = max(1, round(size * ratio))
    image = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(icon_shapes.svg(name, colour).encode())).render(painter, QRectF(0, 0, px, px))
    painter.end()
    out = QPixmap.fromImage(image)
    out.setDevicePixelRatio(ratio)
    return out


def icon(name: str, colour: str, selected: str = "", disabled: str = "", size: int = 16) -> QIcon:
    """A QIcon in ``colour``, with optional colours for the selected and disabled states."""
    result = QIcon()
    result.addPixmap(pixmap(name, colour, size), QIcon.Mode.Normal)
    result.addPixmap(pixmap(name, colour, size), QIcon.Mode.Active)
    if selected:
        result.addPixmap(pixmap(name, selected, size), QIcon.Mode.Selected)
    if disabled:
        result.addPixmap(pixmap(name, disabled, size), QIcon.Mode.Disabled)
    return result
