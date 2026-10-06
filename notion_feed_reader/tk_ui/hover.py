"""Hover previews for Treeview widgets (release-notes table, workspace tree)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Hashable, Optional

from notion_feed_reader.models import Entry
from notion_feed_reader.themes import Theme
from notion_feed_reader.tk_ui import theming
from notion_feed_reader.tk_ui.preview import PreviewRenderer

# content(key) -> (entry to render, property order) or None
ContentFn = Callable[[Hashable], Optional[tuple[Entry, Optional[list[str]]]]]
KeyFn = Callable[[tk.Event], Optional[Hashable]]


class HoverPopup:
    def __init__(self, root: tk.Misc) -> None:
        self.root = root
        self.win = tk.Toplevel(root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.border = tk.Frame(self.win, padx=1, pady=1)
        self.border.pack(fill="both", expand=True)
        self.inner = tk.Frame(self.border)
        self.inner.pack(fill="both", expand=True)
        inner = self.inner
        self.text = tk.Text(inner, width=66, height=22, relief="flat", borderwidth=0, highlightthickness=0)
        sb = ttk.Scrollbar(inner, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        self.text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.renderer = PreviewRenderer(self.text)
        self.key: Optional[Hashable] = None
        self.interpret_markdown = True
        self.apply_theme(theming.current())

    def apply_theme(self, th: Theme) -> None:
        self.border.configure(background=th.border)
        self.inner.configure(background=th.surface)
        self.renderer.apply_theme(th)

    @property
    def visible(self) -> bool:
        return self.win.winfo_ismapped()

    def show_at(self, key: Hashable, entry: Entry, order: Optional[list[str]], x: int, y: int) -> None:
        self.key = key
        self.renderer.render(entry, order, self.interpret_markdown)
        self.win.update_idletasks()
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        px, py = x + 18, y + 14
        if px + w > sw:
            px = max(0, x - w - 12)
        if py + h > sh - 40:
            py = max(0, sh - 40 - h)
        self.win.geometry(f"+{px}+{py}")
        self.win.deiconify()
        self.win.lift()

    def update(self, entry: Entry, order: Optional[list[str]]) -> None:
        top = self.text.yview()[0]
        self.renderer.render(entry, order, self.interpret_markdown)
        self.text.yview_moveto(top)

    def hide(self) -> None:
        self.key = None
        self.win.withdraw()

    def contains_pointer(self) -> bool:
        if not self.visible:
            return False
        widget = self.root.winfo_containing(*self.root.winfo_pointerxy())
        return widget is not None and str(widget).startswith(str(self.win))


class HoverController:
    def __init__(self, root: tk.Misc, content_fn: ContentFn, delay_ms: int = 600) -> None:
        self.root = root
        self.content_fn = content_fn
        self.delay_ms = delay_ms
        self.enabled = True
        self.popup = HoverPopup(root)
        self._pending: Optional[Hashable] = None
        self._pending_pos = (0, 0)
        self._show_job: Optional[str] = None
        self._hide_job: Optional[str] = None
        self.popup.win.bind("<Leave>", lambda _e: self._schedule_hide())
        self.popup.win.bind("<Enter>", lambda _e: self._cancel_hide())

    def watch(self, widget: tk.Widget, key_fn: KeyFn) -> None:
        widget.bind("<Motion>", lambda e: self._on_motion(e, key_fn), add="+")
        widget.bind("<Leave>", lambda _e: self._on_leave(), add="+")
        for seq in ("<ButtonPress>", "<MouseWheel>", "<KeyPress>"):
            widget.bind(seq, lambda _e: self.hide(), add="+")

    def refresh(self, key: Hashable) -> None:
        if self.popup.visible and self.popup.key == key:
            content = self.content_fn(key)
            if content:
                self.popup.update(*content)

    def hide(self) -> None:
        self._cancel_show()
        self._cancel_hide()
        self._pending = None
        self.popup.hide()

    # ----------------------------------------------------------- internals
    def _on_motion(self, event: tk.Event, key_fn: KeyFn) -> None:
        if not self.enabled:
            return
        key = key_fn(event)
        self._pending_pos = (event.x_root, event.y_root)
        if key is None:
            self._cancel_show()
            self._pending = None
            self._schedule_hide()
            return
        self._cancel_hide()
        if key == self.popup.key and self.popup.visible:
            return
        if key != self._pending:
            self._pending = key
            self._cancel_show()
            self._show_job = self.root.after(self.delay_ms, self._show_pending)

    def _on_leave(self) -> None:
        self._cancel_show()
        self._pending = None
        self._schedule_hide()

    def _show_pending(self) -> None:
        self._show_job = None
        key, self._pending = self._pending, None
        if key is None or not self.enabled:
            return
        content = self.content_fn(key)
        if content:
            self.popup.show_at(key, content[0], content[1], *self._pending_pos)

    def _schedule_hide(self) -> None:
        if self.popup.visible and not self._hide_job:
            self._hide_job = self.root.after(300, self._hide_if_away)

    def _hide_if_away(self) -> None:
        self._hide_job = None
        if not self.popup.contains_pointer():
            self.popup.hide()

    def _cancel_show(self) -> None:
        if self._show_job:
            self.root.after_cancel(self._show_job)
            self._show_job = None

    def _cancel_hide(self) -> None:
        if self._hide_job:
            self.root.after_cancel(self._hide_job)
            self._hide_job = None
