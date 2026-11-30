"""Note cards for the middle pane (Tkinter edition): a bold title, a snippet, then the date and field labels.

Tk lists cannot show several lines per row, so the cards are drawn on a Canvas; the selected card is
a rounded white card with an accent outline on the grey note list, like the PyQt6 edition. Each card is
as tall as its contents at the pane's width (and the screen's text size): the title wraps onto a second
line and the labels flow onto more rows when the pane is narrow, instead of being squashed.
A tick box in each card's top-right corner (or Space) ticks the note for exporting, without opening it.
"""
from __future__ import annotations

import bisect
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable, Optional

from notion_feed_reader import themes
from notion_feed_reader.notes import card_spacing, flow_rows, wrap_words
from notion_feed_reader.tk_ui import theming

TITLE_LINES = 2
SNIPPET_LINES = 2


class CardList(ttk.Frame):
    def __init__(self, master, on_select: Callable[[str], None], on_double: Callable[[str], None] = lambda _i: None,
                 on_menu: Callable[[str, tk.Event], None] = lambda _i, _e: None,
                 on_tick: Callable[[str], None] = lambda _i: None,
                 is_ticked: Callable[[str], bool] = lambda _i: False) -> None:
        super().__init__(master)
        self.on_select, self.on_double, self.on_menu = on_select, on_double, on_menu
        self.on_tick, self.is_ticked = on_tick, is_ticked
        self.boxes: dict[str, tuple[int, int, int, int]] = {}  # each card's tick box, in canvas coordinates
        # (id, title, snippet, [(kind, text)…]): kind is "date", "status" or "tag"
        self.items: list[tuple[str, str, str, list[tuple[str, str]]]] = []
        self.tops: list[int] = []  # where each card starts; one more at the end (the total height)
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
        c.bind("<space>", self._tick_selected)
        c.bind("<MouseWheel>", lambda e: c.yview_scroll(int(-e.delta / 120) * 2, "units"))
        c.bind("<Motion>", self._hover)
        c.bind("<Leave>", lambda _e: self._set_hover(None))

    def _hover(self, event) -> None:
        self._set_hover(self._at(event))

    def _set_hover(self, item_id: Optional[str]) -> None:
        if item_id != self.hovered:
            self.hovered = item_id
            self.redraw()

    def set_items(self, items: list[tuple[str, str, str, list[tuple[str, str]]]]) -> None:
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
        if len(self.tops) != len(self.items) + 1:
            return
        n = ids.index(item_id)
        top, bottom, total = self.tops[n], self.tops[n + 1], max(self.tops[-1], 1)
        first, last = self.canvas.yview()
        if top / total < first or bottom / total > last:
            self.canvas.yview_moveto(max(0.0, top / total))

    def redraw(self) -> None:
        c, th = self.canvas, theming.current()
        c.delete("all")
        c.configure(background=th.list_bg)
        width = max(c.winfo_width(), 200)
        snippet_fill = themes.mix(th.text, th.muted, 0.35)
        f_title = tkfont.Font(font=self.title_font)
        f_body = tkfont.Font(font=self.font)
        f_small = tkfont.Font(font=self.small_font)
        title_h, body_h = f_title.metrics("linespace"), f_body.metrics("linespace")
        label_h = f_small.metrics("linespace") + 4
        box = label_h - 2  # the tick box
        sp = card_spacing(width, body_h)  # tighter when narrow, roomier when wide, in step with the text size
        PAD, MARGIN, GAP, LABEL_GAP, RADIUS = sp.pad, sp.margin, sp.gap, sp.label_gap, sp.radius
        x0, x1 = MARGIN, width - MARGIN
        inner = x1 - x0 - 2 * PAD
        left = x0 + PAD
        self.tops = [0]
        self.boxes = {}
        for item_id, title, snippet, labels in self.items:
            title_lines = wrap_words(title, f_title.measure, inner - box - GAP, TITLE_LINES) or ["Untitled"]
            snippet_lines = wrap_words(snippet, f_body.measure, inner, SNIPPET_LINES) if snippet else []
            sized = []
            for kind, text in labels:
                pad = 0 if kind == "date" else 16
                text = _clip(text, f_small, max(20, inner - pad))
                sized.append((kind, text, f_small.measure(text) + pad))
            rows = flow_rows([w for _k, _t, w in sized], inner, LABEL_GAP)
            h = title_h * len(title_lines)
            if snippet_lines:
                h += GAP + body_h * len(snippet_lines)
            if rows:
                h += GAP + 2 + len(rows) * label_h + (len(rows) - 1) * (LABEL_GAP // 2)
            top = self.tops[-1]
            height = h + 2 * PAD + MARGIN
            self.tops.append(top + height)

            y0, y1 = top + MARGIN // 2, top + height - MARGIN // 2
            if item_id == self.selected:
                _round_rect(c, x0, y0, x1, y1, RADIUS, fill=th.surface, outline=themes.mix(th.accent, th.surface, 0.45))
            elif item_id == self.hovered:
                _round_rect(c, x0, y0, x1, y1, RADIUS, fill=themes.mix(th.text, th.list_bg, 0.05), outline="")
            y = y0 + PAD
            bx1, by0 = x1 - PAD, y + max(0, (title_h - box) // 2)
            self.boxes[item_id] = (bx1 - box, by0, bx1, by0 + box)
            self._draw_tick(c, th, self.boxes[item_id], self.is_ticked(item_id),
                            item_id in (self.selected, self.hovered))
            for line in title_lines:
                c.create_text(left, y, text=line, anchor="nw", font=self.title_font, fill=th.text)
                y += title_h
            if snippet_lines:
                y += GAP
                for line in snippet_lines:
                    c.create_text(left, y, text=line, anchor="nw", font=self.font, fill=snippet_fill)
                    y += body_h
            if rows:
                y += GAP + 2
                for row in rows:
                    x = left
                    for i in row:
                        kind, text, w = sized[i]
                        if kind == "date":
                            c.create_text(x, y + label_h // 2, text=text, anchor="w", font=self.small_font,
                                          fill=th.muted)
                        else:
                            bg, fg = _label_colours(th, kind, text)
                            _round_rect(c, x, y, x + w, y + label_h, label_h // 2, fill=bg, outline="")
                            c.create_text(x + w // 2, y + label_h // 2, text=text, font=self.small_font, fill=fg)
                        x += w + LABEL_GAP
                    y += label_h + LABEL_GAP // 2
        c.configure(scrollregion=(0, 0, width, max(self.tops[-1], 1)))
        if not self.items:
            c.create_text(width // 2, 30, text="No notes", fill=th.muted, font=self.font)

    def _at(self, event) -> Optional[str]:
        y = self.canvas.canvasy(event.y)
        if len(self.tops) != len(self.items) + 1 or y < 0 or y >= self.tops[-1]:
            return None
        n = bisect.bisect_right(self.tops, y) - 1
        return self.items[n][0] if 0 <= n < len(self.items) else None

    @staticmethod
    def _draw_tick(c: tk.Canvas, th, rect: tuple[int, int, int, int], ticked: bool, active: bool) -> None:
        """A rounded tick box: filled with the accent and a tick when ticked; faint until hovered."""
        x0, y0, x1, y1 = rect
        r = max(2, (y1 - y0) // 4)
        if ticked:
            _round_rect(c, x0, y0, x1, y1, r, fill=th.accent, outline="")
            w, h = x1 - x0, y1 - y0
            c.create_line(x0 + w * 0.24, y0 + h * 0.52, x0 + w * 0.43, y0 + h * 0.70, x0 + w * 0.77, y0 + h * 0.32,
                          fill=th.accent_text, width=max(2, h // 8), capstyle="round", joinstyle="round")
        else:
            _round_rect(c, x0, y0, x1, y1, r, fill=th.surface,
                        outline=themes.mix(th.text, th.surface, 0.45 if active else 0.25))

    def _on_box(self, event) -> Optional[str]:
        """The card whose tick box is under the mouse (with a few pixels to spare), if any."""
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        for item_id, (x0, y0, x1, y1) in self.boxes.items():
            if x0 - 4 <= x <= x1 + 4 and y0 - 4 <= y <= y1 + 4:
                return item_id
        return None

    def _tick_selected(self, _event=None):
        if self.selected:
            self.on_tick(self.selected)
        return "break"

    def _click(self, event) -> None:
        self.canvas.focus_set()
        boxed = self._on_box(event)
        if boxed:
            self.on_tick(boxed)  # ticks without opening the note
            return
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


def _label_colours(th, kind: str, text: str) -> tuple[str, str]:
    """A status gets its status colour; other field values a quiet grey label."""
    if kind == "status":
        return themes.status_colours(th, text)
    return themes.mix(th.text, th.surface, 0.08), themes.mix(th.text, th.muted, 0.3)


def _clip(text: str, font: tkfont.Font, width: int) -> str:
    """``text`` shortened with "…" to fit ``width`` pixels."""
    if font.measure(text) <= width:
        return text
    while text and font.measure(text + "…") > width:
        text = text[:-1]
    return text.rstrip() + "…"
