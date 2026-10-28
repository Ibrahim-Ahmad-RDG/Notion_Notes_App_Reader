"""Render the Tkinter edition's line icons into notion_feed_reader/tk_ui/icon_data.py.

    python tools/make_tk_icons.py

Tk 8.6 cannot load SVG, so the icons are drawn here once (with Qt's SVG renderer) and stored as
anti-aliased alpha masks at a few sizes; the app colours them for the current theme at runtime
(notion_feed_reader/tk_ui/icons.py). Re-run after changing an icon below.
"""
from __future__ import annotations

import base64
import os
import sys
import zlib
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QByteArray, QRectF, Qt  # noqa: E402
from PyQt6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402
from PyQt6.QtSvg import QSvgRenderer  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "notion_feed_reader" / "tk_ui" / "icon_data.py"
SIZES = (16, 20, 24, 32)

# 24 x 24 line drawings, 2 px strokes, round caps (drawn for this app).
ICONS = {
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "edit": '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/>',
    "external": '<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
    "export": '<path d="M12 15V3M7 8l5-5 5 5M5 14v6h14v-6"/>',
    "offline": '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>',
    "history": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "settings": '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/>'
                '<circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    "filter": '<path d="M4 6h16M7 12h10M10 18h4"/>',
    "cards": '<rect x="4" y="4" width="16" height="6" rx="1.5"/><rect x="4" y="14" width="16" height="6" rx="1.5"/>',
    "table": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M3 15h18M9 4v16"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "workspace": '<path d="M4 21V5a2 2 0 0 1 2-2h7a2 2 0 0 1 2 2v16M15 9h3a2 2 0 0 1 2 2v10M2.5 21h19'
                 'M8 7.5h3M8 11.5h3M8 15.5h3"/>',
    "teamspace": '<circle cx="9" cy="8" r="3.2"/><path d="M3 20a6 6 0 0 1 12 0M16 4.8a3.2 3.2 0 0 1 0 6.4'
                 'M17.5 14.2A6 6 0 0 1 21 20"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "page": '<path d="M6 3h8.5L19 7.5V21H6z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
    "database": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M9 10v10"/>',
    "pin": '<path d="M12 17v5M9 3h6l-1 7 4 3H6l4-3z"/>',
    "code": '<path d="m8 7-5 5 5 5M16 7l5 5-5 5"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 '
            '5.7 5.7l1-1"/>',
    "bullet": '<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1.2" fill="#000"/>'
              '<circle cx="4.5" cy="12" r="1.2" fill="#000"/><circle cx="4.5" cy="18" r="1.2" fill="#000"/>',
    "number": '<path d="M10 6h10M10 12h10M10 18h10M4 4.5 5.5 4v4.5M3.6 14.2c.4-.8 2.6-1.1 2.6.4 0 1.1-2.6 1.8-2.6 '
              '3.4h2.8"/>',
    "todo": '<rect x="3.5" y="3.5" width="17" height="17" rx="3"/><path d="m8 12 3 3 5-6"/>',
    "quote": '<path d="M5 5v14M10 8h10M10 12h10M10 16h6"/>',
    "callout": '<path d="M9 18h6M10 21.5h4M12 2.5a6.5 6.5 0 0 0-3.8 11.8V16h7.6v-1.7A6.5 6.5 0 0 0 12 2.5z"/>',
    "codeblock": '<rect x="3" y="3.5" width="18" height="17" rx="3"/><path d="m10 9-3 3 3 3M14 9l3 3-3 3"/>',
    "divider": '<path d="M3 12h18"/><path d="M8 6h8M8 18h8" opacity=".45"/>',
    "image": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.6"/>'
             '<path d="m21 16-5-5-9 9"/>',
    "chevron": '<path d="m7 10 5 5 5-5"/>',
}


# Pixel snapping, so straight lines are crisp instead of smeared across two pixel rows:
# (stroke width in screen pixels, shift in screen pixels) for each size. Odd widths need a half-pixel shift.
SNAP = {16: (1.0, 0.5), 20: (2.0, 0.0), 24: (2.0, 0.0), 32: (2.0, 0.0)}


def svg(body: str, size: int = 24) -> bytes:
    width_px, shift_px = SNAP.get(size, (2.0, 0.0))
    unit = 24 / size  # view-box units per screen pixel
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#000" '
            f'stroke-width="{width_px * unit:g}" stroke-linecap="round" stroke-linejoin="round">'
            f'<g transform="translate({shift_px * unit:g} {shift_px * unit:g})">{body}</g></svg>').encode()


def alpha_mask(body: str, size: int) -> bytes:
    renderer = QSvgRenderer(QByteArray(svg(body, size)))
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return bytes(image.pixelColor(x, y).alpha() for y in range(size) for x in range(size))


def main() -> int:
    QGuiApplication(sys.argv[:1])
    lines = ['"""Alpha masks of the Tkinter line icons (generated by tools/make_tk_icons.py - do not edit)."""',
             "", f"SIZES = {SIZES!r}", "", "# name -> size -> base64(zlib(size*size alpha bytes))", "MASKS = {"]
    for name, body in ICONS.items():
        lines.append(f"    {name!r}: {{")
        for size in SIZES:
            data = base64.b64encode(zlib.compress(alpha_mask(body, size), 9)).decode()
            lines.append(f"        {size}: {data!r},")
        lines.append("    },")
    lines.append("}")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {len(ICONS)} icons x {len(SIZES)} sizes -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
