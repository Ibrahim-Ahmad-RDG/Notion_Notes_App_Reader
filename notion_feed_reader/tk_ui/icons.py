"""Line icons for the Tkinter edition, coloured for the current theme.

The shapes are stored as anti-aliased alpha masks (icon_data.py, made by tools/make_tk_icons.py);
an icon in a given colour is a small RGBA PNG built here in plain Python, which Tk 8.6 can show.
Widgets register the icon they show and the theme colour it takes (``bind``), and ``refresh``
recolours them all when the theme changes.
"""
from __future__ import annotations

import base64
import struct
import tkinter as tk
import zlib
from typing import Optional

from notion_feed_reader.themes import Theme
from notion_feed_reader.tk_ui.icon_data import MASKS, SIZES


def png(colour: str, mask: bytes, size: int) -> bytes:
    """An RGBA PNG of ``size`` x ``size`` pixels: ``colour`` everywhere, ``mask`` as the alpha channel."""
    c = colour.lstrip("#")
    rgb = bytes((int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)))
    rows = b"".join(b"\x00" + b"".join(rgb + bytes((a,)) for a in mask[y * size:(y + 1) * size])
                    for y in range(size))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def layered_png(layers: list[tuple[str, bytes]], size: int) -> bytes:
    """Several masks in their own colours, laid over each other in order, as one RGBA PNG."""
    rgba = [[0.0, 0.0, 0.0, 0.0] for _ in range(size * size)]
    for colour, mask in layers:
        c = colour.lstrip("#")
        r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
        for i, a in enumerate(mask):
            if not a:
                continue
            fa = a / 255
            px = rgba[i]
            out_a = fa + px[3] * (1 - fa)
            for k, v in enumerate((r, g, b)):
                px[k] = (v * fa + px[k] * px[3] * (1 - fa)) / out_a
            px[3] = out_a
    rows = b"".join(b"\x00" + bytes(int(round(v if k < 3 else v * 255)) for px in rgba[y * size:(y + 1) * size]
                                    for k, v in enumerate(px)) for y in range(size))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def icon_size(root: tk.Misc, base: int = 16) -> int:
    """The stored size closest to ``base`` px at the screen's scaling (16 px at 100 %, 20 at 125 %...)."""
    try:
        factor = float(root.tk.call("tk", "scaling")) / (96 / 72)
    except (tk.TclError, ValueError):
        factor = 1.0
    want = base * max(factor, 1.0)
    return min(SIZES, key=lambda s: abs(s - want))


class Icons:
    def __init__(self, root: tk.Misc) -> None:
        self.root = root
        self.size = icon_size(root)
        self._cache: dict[tuple[str, str, int], tk.PhotoImage] = {}
        self._masks: dict[tuple[str, int], bytes] = {}
        self._bound: list[tuple[tk.Misc, str, str, Optional[str], Optional[str]]] = []
        self.theme: Optional[Theme] = None

    def image(self, name: str, colour: str, size: Optional[int] = None) -> tk.PhotoImage:
        size = size or self.size
        key = (name, colour, size)
        if key not in self._cache:
            mask_key = (name, size)
            if mask_key not in self._masks:
                self._masks[mask_key] = zlib.decompress(base64.b64decode(MASKS[name][size]))
            data = base64.b64encode(png(colour, self._masks[mask_key], size))
            self._cache[key] = tk.PhotoImage(master=self.root, data=data, format="png")
        return self._cache[key]

    def spec(self, name: str, role: str, disabled: Optional[str] = None, selected: Optional[str] = None):
        """A ttk ``image`` value for the current theme: normal, and optional disabled / selected colours."""
        t = self.theme
        assert t is not None, "Icons.refresh(theme) first"
        out: list = [self.image(name, getattr(t, role))]
        if selected:
            out += ["selected", self.image(name, getattr(t, selected))]
        if disabled:
            out += ["disabled", self.image(name, getattr(t, disabled))]
        return out if len(out) > 1 else out[0]

    def bind(self, widget: tk.Misc, name: str, role: str = "text", disabled: Optional[str] = "muted",
             selected: Optional[str] = None) -> None:
        """Show icon ``name`` on a ttk button or label, in the theme colour ``role`` (a Theme attribute)."""
        self._bound.append((widget, name, role, disabled, selected))
        if self.theme is not None:
            self._apply(widget, name, role, disabled, selected)

    def refresh(self, theme: Theme) -> None:
        self.theme = theme
        self._check_boxes(theme)
        alive = []
        for item in self._bound:
            try:
                self._apply(*item)
                alive.append(item)
            except tk.TclError:  # the widget was destroyed
                pass
        self._bound = alive

    def _mask(self, name: str, size: int) -> bytes:
        if (name, size) not in self._masks:
            self._masks[(name, size)] = zlib.decompress(base64.b64decode(MASKS[name][size]))
        return self._masks[(name, size)]

    def _layered(self, layers: list[tuple[str, str]]) -> tk.PhotoImage:
        key = ("+".join(f"{n}:{c}" for n, c in layers), "", self.size)
        if key not in self._cache:
            data = layered_png([(c, self._mask(n, self.size)) for n, c in layers], self.size)
            self._cache[key] = tk.PhotoImage(master=self.root, data=base64.b64encode(data), format="png")
        return self._cache[key]

    def _check_boxes(self, t: Theme) -> None:
        """Check boxes like the PyQt6 edition: a rounded box, filled green with a white tick when ticked."""
        from tkinter import ttk
        off = self._layered([("checkbox_fill", t.input), ("checkbox", t.strong_border)])
        on = self._layered([("checkbox_fill", t.accent), ("tick", t.accent_text)])
        off_dis = self._layered([("checkbox_fill", t.alt_row), ("checkbox", t.border)])
        on_dis = self._layered([("checkbox_fill", t.strong_border), ("tick", t.surface)])
        style = ttk.Style(self.root)
        element = f"Box{t.key}.indicator"  # one element per theme: ttk cannot redefine an element
        if element not in style.element_names():
            style.element_create(element, "image", off, ("disabled", "selected", on_dis), ("selected", on),
                                 ("disabled", off_dis), sticky="", padding=(0, 0, 8, 0))
            self._keep = getattr(self, "_keep", []) + [off, on, off_dis, on_dis]
        style.layout("TCheckbutton", [("Checkbutton.padding", {"sticky": "nswe", "children": [
            (element, {"side": "left", "sticky": ""}),
            ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
                ("Checkbutton.label", {"sticky": "nswe"})]})]})])

    def _apply(self, widget, name, role, disabled, selected) -> None:
        widget.configure(image=self.spec(name, role, disabled, selected), compound="left")
