"""Offline library window (Tkinter edition): the pages and databases saved for use without a connection."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, Optional

from notion_feed_reader.offline import OfflineStore, SavedFeed

COLUMNS = (("title", "Page or database", 300), ("workspace", "Workspace", 180), ("notes", "Notes", 60),
           ("contents", "Page content saved", 130), ("saved", "Saved", 130))


def size_text(size: int) -> str:
    return f"{size / 1_048_576:.1f} MB" if size >= 1_048_576 else f"{max(1, size // 1024)} KB"


class OfflineWindow(tk.Toplevel):
    def __init__(self, master: tk.Misc, store: OfflineStore, account: str, *,
                 open_feed: Optional[Callable[[str], None]] = None) -> None:
        super().__init__(master)
        self.title("Offline library")
        self.geometry("920x520")
        self.minsize(600, 320)
        self.transient(master.winfo_toplevel())
        self.store, self.account, self.open_feed = store, account, open_feed
        self.feeds: dict[str, SavedFeed] = {}

        body = ttk.Frame(self, padding=8)
        body.pack(fill="both", expand=True)
        ttk.Label(body, wraplength=860, justify="left",
                  text="Pages and databases you have opened are saved on this computer, so you can read, filter "
                       "and export them without a connection. Use File → Save for offline use to also save "
                       "every note's page content.").pack(anchor="w", pady=(0, 6))
        frame = ttk.Frame(body)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=[c[0] for c in COLUMNS], show="headings", selectmode="browse")
        for key, label, width in COLUMNS:
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, stretch=key == "title",
                             anchor="e" if key in ("notes", "contents") else "w")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._update_buttons())
        self.tree.bind("<Double-Button-1>", lambda _e: self._open())
        self.tree.bind("<Return>", lambda _e: self._open())
        self.tree.bind("<Delete>", lambda _e: self._delete())
        self.summary = ttk.Label(body, style="Muted.TLabel")
        self.summary.pack(anchor="w", pady=(6, 0))

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(8, 0))
        self.open_btn = ttk.Button(buttons, text="Open", command=self._open)
        self.open_btn.pack(side="left")
        self.delete_btn = ttk.Button(buttons, text="Delete", command=self._delete)
        self.delete_btn.pack(side="left", padx=4)
        ttk.Button(buttons, text="Clear all…", command=self._clear).pack(side="left")
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda _e: self.destroy())
        self.reload()
        self.tree.focus_set()

    def reload(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self.feeds.clear()
        saved = self.store.saved_feeds(self.account)
        for f in saved:
            iid = self.tree.insert("", "end", values=(f.title, f.workspace, f.notes, f"{f.contents} of {f.notes}",
                                                      f.saved_at.replace("T", " ")[:16]))
            self.feeds[iid] = f
        if saved:
            first = self.tree.get_children()[0]
            self.tree.selection_set(first)
            self.tree.focus(first)
        self.summary.configure(text=f"{len(saved)} saved · {size_text(self.store.size_bytes())} on disk · "
                                    f"{self.store.path}")
        self._update_buttons()

    def current(self) -> Optional[SavedFeed]:
        selected = self.tree.selection()
        return self.feeds.get(selected[0]) if selected else None

    def _update_buttons(self) -> None:
        on = self.current() is not None
        self.open_btn.state(["!disabled"] if on and self.open_feed else ["disabled"])
        self.delete_btn.state(["!disabled"] if on else ["disabled"])

    def _open(self) -> None:
        f = self.current()
        if f and self.open_feed:
            self.open_feed(f.id)
            self.destroy()

    def _delete(self) -> None:
        f = self.current()
        if f and messagebox.askyesno("Offline library", f"Delete the saved copy of “{f.title}”?", parent=self):
            self.store.delete_feed(self.account, f.id)
            self.reload()

    def _clear(self) -> None:
        if messagebox.askyesno("Offline library", "Delete every saved copy (all accounts) from this computer?",
                               parent=self):
            self.store.clear()
            self.reload()
