"""Pictures in the note preview and the note editor (PyQt6 edition).

Qt asks a text view for each <img> through ``loadResource``. ``ImageLoader`` downloads pictures in
the background (through the Notion client, see notion_feed_reader.images) and ``RemoteImagesMixin``
shows a placeholder until a picture arrives, then swaps it in, scaled to fit the view.
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QObject, QUrl, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPainter, QTextDocument
from PyQt6.QtWidgets import QTextBrowser

from notion_feed_reader import images
from notion_feed_reader.ui.workers import TaskRunner

MAX_WIDTH = 720  # pictures wider than this (or than the view) are scaled down


class ImageLoader(QObject):
    """Downloads pictures in the background; ``loaded`` carries the link when one is ready."""

    loaded = pyqtSignal(str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.get_source = lambda: None    # returns the Notion client in use
        self.cache = images.ImageCache()
        self.runner = TaskRunner(self)
        self._pending: set[str] = set()

    def get(self, url: str) -> Optional[bytes]:
        return self.cache.get(url)

    def request(self, url: str) -> None:
        if url in self._pending or self.cache.failed(url) or self.cache.get(url) is not None:
            return
        self._pending.add(url)

        def done(_data) -> None:
            self._pending.discard(url)
            self.loaded.emit(url)

        def failed(_exc) -> None:
            self._pending.discard(url)
            self.cache.mark_failed(url)
            self.loaded.emit(url)  # show the "could not load" placeholder

        self.runner.run(images.fetch, self.get_source(), url, self.cache, on_done=done, on_failed=failed,
                        lock=None)



def placeholder(text: str, width: int = 260, height: int = 64) -> QImage:
    """A light box with a short text, shown while a picture loads (or when it cannot be shown)."""
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(127, 127, 127, 28))
    p = QPainter(image)
    p.setPen(QColor(127, 127, 127))
    p.drawText(image.rect(), Qt.AlignmentFlag.AlignCenter, text)
    p.end()
    return image


class RemoteImagesMixin:
    """For QTextBrowser / QTextEdit subclasses: load <img> pictures through an ImageLoader."""

    image_loader: Optional[ImageLoader] = None

    def set_image_loader(self, loader: Optional[ImageLoader]) -> None:
        self.image_loader = loader
        self._waiting: set[str] = set()
        if loader is not None:
            loader.loaded.connect(self._image_ready)

    def _image_key(self, url: QUrl) -> str:
        return url.toString(QUrl.ComponentFormattingOption.FullyEncoded)

    def _picture(self, key: str) -> Optional[QImage]:
        data = self.image_loader.get(key) if self.image_loader else None
        if data is None:
            return None
        image = QImage.fromData(data)
        if image.isNull():
            return placeholder("Picture cannot be shown")
        width = min(MAX_WIDTH, max(160, self.viewport().width() - 70))
        if image.width() > width:
            image = image.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
        return image

    def loadResource(self, kind: int, url: QUrl):  # noqa: N802
        if kind != QTextDocument.ResourceType.ImageResource.value or self.image_loader is None:
            return super().loadResource(kind, url)
        key = url.toLocalFile() if url.isLocalFile() else self._image_key(url)
        if url.scheme() not in ("http", "https") and not url.isLocalFile():
            return super().loadResource(kind, url)
        image = self._picture(key)
        if image is not None:
            return image
        if self.image_loader.cache.failed(key):
            return placeholder("Picture could not be loaded")
        self._waiting.add(key)
        self.image_loader.request(key)
        return placeholder("Loading picture…")

    def _image_ready(self, key: str) -> None:
        if key not in getattr(self, "_waiting", set()):
            return
        self._waiting.discard(key)
        image = self._picture(key) or placeholder("Picture could not be loaded")
        doc = self.document()
        url = QUrl.fromLocalFile(key) if images.is_local(key) else QUrl(key)
        doc.addResource(QTextDocument.ResourceType.ImageResource.value, url, image)
        doc.markContentsDirty(0, doc.characterCount())


class ImageTextBrowser(RemoteImagesMixin, QTextBrowser):
    """The note preview: a text browser that shows the note's pictures."""
