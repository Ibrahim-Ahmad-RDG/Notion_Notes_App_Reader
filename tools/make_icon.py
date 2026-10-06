"""Draw the application icon and write it as PNG and multi-size ICO.

The icon is a note page with text lines and an orange feed badge on a
teal-to-indigo tile: "feed + note reader". It deliberately does not use
Notion's logo. Each size is drawn as vectors (not scaled down from a big
bitmap) so small sizes stay crisp, and small sizes get fewer details.

Usage:  python tools/make_icon.py
Writes: notion_feed_reader/assets/app.ico          16-256 px, multi-size
        notion_feed_reader/assets/app.png          256 px
        notion_feed_reader/assets/app-32.png
        notion_feed_reader/assets/png/app-<n>.png  16 ... 1024 px (window icons, high-res artwork)
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen

ASSETS = Path(__file__).resolve().parents[1] / "notion_feed_reader" / "assets"
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)          # sizes inside app.ico
PNG_SIZES = (16, 24, 32, 48, 64, 128, 256, 512, 1024)  # stand-alone PNGs

TILE_TOP = QColor("#1b8a8f")
TILE_BOTTOM = QColor("#27408b")
PAGE = QColor("#ffffff")
FOLD = QColor("#d8e3f0")
LINE = QColor("#9aa9bf")
ACCENT = QColor("#f2902b")


def draw(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 256.0  # design grid is 256 x 256

    # Tile
    tile = QRectF(8 * s, 8 * s, 240 * s, 240 * s)
    grad = QLinearGradient(tile.topLeft(), tile.bottomRight())
    grad.setColorAt(0, TILE_TOP)
    grad.setColorAt(1, TILE_BOTTOM)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(grad))
    p.drawRoundedRect(tile, 52 * s, 52 * s)

    # Note page with a folded corner
    left, top, right, bottom, fold = 58, 40, 178, 206, 34
    page = QPainterPath()
    page.moveTo(left * s, (top + 10) * s)
    page.quadTo(left * s, top * s, (left + 10) * s, top * s)
    page.lineTo((right - fold) * s, top * s)
    page.lineTo(right * s, (top + fold) * s)
    page.lineTo(right * s, (bottom - 10) * s)
    page.quadTo(right * s, bottom * s, (right - 10) * s, bottom * s)
    page.lineTo((left + 10) * s, bottom * s)
    page.quadTo(left * s, bottom * s, left * s, (bottom - 10) * s)
    page.closeSubpath()
    p.setBrush(PAGE)
    p.drawPath(page)
    corner = QPainterPath()
    corner.moveTo((right - fold) * s, top * s)
    corner.lineTo((right - fold) * s, (top + fold - 6) * s)
    corner.quadTo((right - fold) * s, (top + fold) * s, (right - fold + 6) * s, (top + fold) * s)
    corner.lineTo(right * s, (top + fold) * s)
    corner.closeSubpath()
    p.setBrush(FOLD)
    p.drawPath(corner)

    # Text lines (fewer, thicker at small sizes so they stay readable)
    if size >= 24:
        rows = [(78, 112), (78, 150), (78, 130), (78, 104)] if size >= 48 else [(78, 140), (78, 112)]
        gap = 26 if size >= 48 else 34
        thickness = 10 if size >= 48 else 14
        p.setPen(QPen(LINE, thickness * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        y = 92
        for x0, x1 in rows:
            p.drawLine(QPointF(x0 * s, y * s), QPointF(x1 * s, y * s))
            y += gap

    # Feed badge: orange disc with the classic feed symbol (dot + two arcs)
    cx, cy, r = 176, 176, 54 if size >= 32 else 62
    p.setPen(QPen(QColor(255, 255, 255), 8 * s))
    p.setBrush(ACCENT)
    p.drawEllipse(QPointF(cx * s, cy * s), r * s, r * s)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#ffffff"))
    ox, oy = cx - 24, cy + 24  # origin of the arcs (bottom-left of the symbol)
    p.drawEllipse(QPointF((ox + 6) * s, (oy - 6) * s), 8 * s, 8 * s)
    pen = QPen(QColor("#ffffff"), (9 if size >= 32 else 12) * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    arcs = (26, 46) if size >= 32 else (34,)
    for radius in arcs:
        rect = QRectF((ox - radius) * s, (oy - radius) * s, 2 * radius * s, 2 * radius * s)
        p.drawArc(rect, 0 * 16, 90 * 16)
    p.end()
    return img


def png_bytes(img: QImage) -> bytes:
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(data)


def write_ico(path: Path, images: dict[int, bytes]) -> None:
    """ICO container with PNG-compressed entries (supported since Windows Vista)."""
    sizes = sorted(images)
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries, blobs = b"", b""
    for size in sizes:
        blob = images[size]
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
        blobs += blob
    path.write_bytes(header + entries + blobs)


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])  # noqa: F841 (needed for painting)
    ASSETS.mkdir(parents=True, exist_ok=True)
    images = {size: png_bytes(draw(size)) for size in SIZES}
    write_ico(ASSETS / "app.ico", images)
    (ASSETS / "app.png").write_bytes(images[256])
    (ASSETS / "app-32.png").write_bytes(images[32])
    png_dir = ASSETS / "png"
    png_dir.mkdir(exist_ok=True)
    for size in PNG_SIZES:
        (png_dir / f"app-{size}.png").write_bytes(images.get(size) or png_bytes(draw(size)))
    print(f"Wrote icon set to {ASSETS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
