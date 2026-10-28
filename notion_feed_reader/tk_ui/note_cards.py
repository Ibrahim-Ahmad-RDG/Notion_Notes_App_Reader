"""Note cards for the middle pane (Tkinter edition): title, a snippet, the date and a coloured status label.

Tk lists cannot show several lines per row, so the cards are drawn on a Canvas; the selected card is
a rounded white card with an accent outline on the grey note list, like the PyQt6 edition.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable, Optional

from notion_feed_reader import themes
from notion_feed_reader.tk_ui import theming

PAD = 14
MARGIN = 6
CARD_HEIGHT = 104
RADIUS = 10


class CardList(ttk.Frame):
    def __init__(self, master, on_select: Callable[[str], None], on_double: Callable[[str], None] = lambda _i: None,
                 on_menu: Callable[[str, tk.Event], None] = lambda _i, _e: None) -> None:
        super().__init__(master)
        self.on_select, self.on_double, self.on_menu = on_select, on_double, on_menu
        self.items: list[tuple[str, str, str, str, str]] = []  # (id, title, snippet, date, status)
        self.selected: Optional[str] = None
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, takefocus=True, width=380)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview, style="Pane.Vertical.TScrollbar")
        self.canvas.configure(yscrollcommand=theming.autohide(sb))
        self.canvas.pack(side="left", fill="both", expand=True)
        family = theming.ui_family()
        self.font = (family, 10)
        self.small_font = (family, 9)
        self.title_font = (family, 11, "bold")
        self.hovered: Optional[str] = None
        c = self.canvas
        c.bind("<Configure>", lambda _e: self.redraw())
        c.bind("<Button-1>", self._click)
        c.bind("<Double-Button-1>", lambda e: self._at(e) and self.on_double(self._at(e)))
        c.bind("<Button-3>", self._menu)
        c.bind("<Up>", lambda _e: self._step(-1))
        c.bind("<Down>", lambda _e: self._step(1))
        c.bind("<MouseWheel>", lambda e: c.yview_scroll(int(-e.delta / 120) * 2, "units"))
        c.bind("<Motion>", self._hover)
        c.bind("<Leave>", lambda _e: self._set_hover(None))

    def _hover(self, event) -> None:
        self._set_hover(self._at(event))

    def _set_hover(self, item_id: Optional[str]) -> None:
        if item_id != self.hovered:
            self.hovered = item_id
            self.redraw()

    def set_items(self, items: list[tuple[str, str, str, str, str]]) -> None:
        self.items = items
        if self.selected not in {i[0] for i in items}:
            self.selected = None
        self.redraw()

    def select(self, item_id: Optional[str]) -> None:
        if item_id != self.selected:
            self.selected = item_id
            self.redraw()
            self.see(item_id)

    def see(self, item_id: Optional[str]) -> None:
        ids = [i[0] for i in self.items]
        if item_id not in ids or not self.items:
            return
        top = ids.index(item_id) * CARD_HEIGHT
        total = len(self.items) * CARD_HEIGHT
        first, last = self.canvas.yview()
        if top / total < first or (top + CARD_HEIGHT) / total > last:
            self.canvas.yview_moveto(max(0.0, top / total))

    def redraw(self) -> None:
        c, th = self.canvas, theming.current()
        c.delete("all")
        c.configure(background=th.list_bg)
        width = max(c.winfo_width(), 200)
        snippet_fill = themes.mix(th.text, th.muted, 0.35)
        measure = tkfont.Font(font=self.font)
        small = tkfont.Font(font=self.small_font)
        for n, (item_id, title, snippet, date, status) in enumerate(self.items):
            top = n * CARD_HEIGHT
            x0, y0, x1, y1 = MARGIN, top + MARGIN // 2, width - MARGIN, top + CARD_HEIGHT - MARGIN // 2
            if item_id == self.selected:
                _round_rect(c, x0, y0, x1, y1, RADIUS, fill=th.surface, outline=themes.mix(th.accent, th.surface, 0.45))
            elif item_id == self.hovered:
                _round_rect(c, x0, y0, x1, y1, RADIUS, fill=themes.mix(th.text, th.list_bg, 0.05), outline="")
            inner = x1 - x0 - 2 * PAD
            left = x0 + PAD
            c.create_text(left, y0 + PAD - 2, text=_fit(title, inner, 11), anchor="nw", font=self.title_font,
                          fill=th.text)
            y = y0 + PAD + 22
            for line in _two_lines(snippet, measure, inner):
                c.create_text(left, y, text=line, anchor="nw", font=self.font, fill=snippet_fill)
                y += measure.metrics("linespace")
            base = y1 - PAD - small.metrics("linespace") + 2
            x = left
            if date:
                c.create_text(x, base, text=date, anchor="nw", font=self.small_font, fill=th.muted)
                x += small.measure(date) + 10
            if status:
                bg, fg = themes.status_colours(th, status)
                h = small.metrics("linespace") + 4
                w = small.measure(status) + 16
                _round_rect(c, x, base - 2, x + w, base - 2 + h, h // 2, fill=bg, outline="")
                c.create_text(x + w // 2, base - 2 + h // 2, text=status, font=self.small_font, fill=fg)
        c.configure(scrollregion=(0, 0, width, max(len(self.items) * CARD_HEIGHT, 1)))
        if not self.items:
            c.create_text(width // 2, 30, text="No notes", fill=th.muted, font=self.font)

    def _at(self, event) -> Optional[str]:
        y = self.canvas.canvasy(event.y)
        n = int(y // CARD_HEIGHT)
        return self.items[n][0] if 0 <= n < len(self.items) else None

    def _click(self, event) -> None:
        self.canvas.focus_set()
        item_id = self._at(event)
        if item_id:
            self.select(item_id)
            self.on_select(item_id)

    def _menu(self, event) -> None:
        item_id = self._at(event)
        if item_id:
            self.select(item_id)
            self.on_select(item_id)
        self.on_menu(item_id, event)

    def _step(self, step: int):
        ids = [i[0] for i in self.items]
        if not ids:
            return "break"
        n = ids.index(self.selected) + step if self.selected in ids else 0
        n = max(0, min(len(ids) - 1, n))
        self.select(ids[n])
        self.on_select(ids[n])
        return "break"


def _round_rect(c: tk.Canvas, x0: float, y0: float, x1: float, y1: float, r: float, **kw) -> int:
    """A rounded rectangle (a smoothed polygon; Tk has no rounded shapes)."""
    r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
           x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return c.create_polygon(pts, smooth=True, splinesteps=12, **kw)


def _two_lines(text: str, font: tkfont.Font, width: int) -> list[str]:
    """Word-wrap ``text`` into at most two lines, the second ending in … when cut."""
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and font.measure(trial) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    if len(lines) > 2:
        lines = [lines[0], " ".join(lines[1:])]
    out = []
    for line in lines:
        if font.measure(line) > width:
            while line and font.measure(line + "…") > width:
                line = line[:-1]
            line = line.rstrip() + "…"
        out.append(line)
    return out


def _fit(text: str, pixels: int, size: int) -> str:
    """Shorten a title with "…" to fit roughly within ``pixels``."""
    limit = max(8, pixels // (size - 3))
    return text if len(text) <= limit else text[:limit - 1] + "…"
