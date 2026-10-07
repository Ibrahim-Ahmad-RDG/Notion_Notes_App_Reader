"""Getting started guide window (Tkinter edition)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Optional

from notion_feed_reader.guide import load_guide
from notion_feed_reader.tk_ui import theming
from notion_feed_reader.tk_ui.preview import PreviewRenderer


class GuideWindow(tk.Toplevel):
    """Sections on the left, the guide on the right.

    With ``first_run`` the window is the welcome screen: its button reads
    "Continue to sign in" and ``show()`` blocks until it is closed.
    """

    def __init__(self, master: tk.Misc, first_run: bool = False, font_size: Optional[int] = None) -> None:
        super().__init__(master)
        self.title("Getting started guide")
        self.geometry("1080x760")
        self.minsize(720, 480)
        self.transient(master.winfo_toplevel())
        t = theming.current()
        self.guide = load_guide()

        body = ttk.Frame(self, padding=8)
        body.pack(fill="both", expand=True)
        panes = ttk.PanedWindow(body, orient="horizontal")
        panes.pack(fill="both", expand=True)

        left = ttk.Frame(panes)
        ttk.Label(left, text="Contents", font=("TkDefaultFont", 10, "bold")).pack(anchor="w", pady=(0, 4))
        self.toc = tk.Listbox(left, activestyle="none", exportselection=False, relief="flat", borderwidth=0,
                              highlightthickness=1, background=t.surface, foreground=t.text,
                              selectbackground=t.accent, selectforeground=t.accent_text,
                              highlightbackground=t.border, width=38)
        self.toc.pack(fill="both", expand=True)
        for section in self.guide.sections:
            self.toc.insert("end", "  " + section.title)
        self.toc.bind("<<ListboxSelect>>", self._jump)
        panes.add(left, weight=0)

        right = ttk.Frame(panes)
        self.text = tk.Text(right, relief="flat", borderwidth=1, highlightthickness=1)
        sb = ttk.Scrollbar(right, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        self.text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        panes.add(right, weight=1)

        self.renderer = PreviewRenderer(self.text)
        if font_size:
            self.renderer.set_base_size(font_size)
        self.marks = self.renderer.render_sections(self.guide.title, self.guide.sections)

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(8, 0))
        label = "Continue to sign in" if first_run else "Close"
        ttk.Button(buttons, text=label, command=self.destroy, default="active").pack(side="right")
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self.destroy())
        self.toc.selection_set(0)
        self.focus_set()

    def _jump(self, _event=None) -> None:
        selected = self.toc.curselection()
        if selected:
            self.show_section(selected[0])

    def show_section(self, index: int) -> None:
        self.text.yview(self.marks[index])

    def select_section(self, title_part: str) -> None:
        """Jump to the first section whose title contains ``title_part``."""
        for i, section in enumerate(self.guide.sections):
            if title_part.lower() in section.title.lower():
                self.toc.selection_clear(0, "end")
                self.toc.selection_set(i)
                self.toc.see(i)
                self.update_idletasks()
                self.show_section(i)
                return

    def show(self) -> None:
        """Modal: block until the window is closed."""
        self.grab_set()
        self.wait_window(self)
