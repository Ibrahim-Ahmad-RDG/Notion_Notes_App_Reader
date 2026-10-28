"""Note cards for the middle pane (Tkinter edition): title, date and status, and a snippet, like Evernote.

Tk lists cannot show several lines per row, so the cards are drawn on a Canvas.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable, Optional

from notion_feed_reader.tk_ui import theming

PAD = 12
CARD_HEIGHT = 86


class CardList(ttk.Frame):
    def __init__(self, master, on_select: Callable[[str], None], on_double: Callable[[str], None] = lambda _i: None,
                 on_menu: Callable[[str, tk.Event], None] = lambda _i, _e: None) -> None:
        super().__init__(master)
        self.on_select, self.on_double, self.on_menu = on_select, on_double, on_menu
        self.items: list[tuple[str, str, str, str]] = []  # (id, title, snippet, details)
        self.selected: Optional[str] = None
        self.canvas = tk.Canvas(self, highlightthickness=1, borderwidth=0, takefocus=True, width=380)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        base = tkfont.nametofont("TkDefaultFont").actual()
        self.font = (base["family"], 10)
        self.title_font = (base["family"], 11, "bold")
        c = self.canvas
        c.bind("<Configure>", lambda _e: self.redraw())
        c.bind("<Button-1>", self._click)
        c.bind("<Double-Button-1>", lambda e: self._at(e) and self.on_double(self._at(e)))
        c.bind("<Button-3>", self._menu)
        c.bind("<Up>", lambda _e: self._step(-1))
        c.bind("<Down>", lambda _e: self._step(1))
        c.bind("<MouseWheel>", lambda e: c.yview_scroll(int(-e.delta / 120) * 2, "units"))

    def set_items(self, items: list[tuple[str, str, str, str]]) -> None:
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
        c.configure(background=th.surface, highlightbackground=th.border, highlightcolor=th.accent)
        width = max(c.winfo_width(), 200)
        for n, (item_id, title, snippet, details) in enumerate(self.items):
            top = n * CARD_HEIGHT
            selected = item_id == self.selected
            if selected:
                c.create_rectangle(0, top, width, top + CARD_HEIGHT, fill=th.accent, outline="")
            else:
                c.create_line(PAD, top + CARD_HEIGHT - 1, width - PAD, top + CARD_HEIGHT - 1, fill=th.border)
            fg = th.accent_text if selected else th.text
            muted = th.accent_text if selected else th.muted
            c.create_text(PAD, top + PAD, text=_fit(title, width - 2 * PAD, 11), anchor="nw", font=self.title_font,
                          fill=fg)
            y = top + PAD + 20
            if details:
                c.create_text(PAD, y, text=details, anchor="nw", font=self.font, fill=muted if selected else th.link)
                y += 18
            if snippet:
                c.create_text(PAD, y, text=snippet, anchor="nw", font=self.font, fill=muted, width=width - 2 * PAD)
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


def _fit(text: str, pixels: int, size: int) -> str:
    """Shorten a title with "…" to fit roughly within ``pixels``."""
    limit = max(8, pixels // (size - 3))
    return text if len(text) <= limit else text[:limit - 1] + "…"
