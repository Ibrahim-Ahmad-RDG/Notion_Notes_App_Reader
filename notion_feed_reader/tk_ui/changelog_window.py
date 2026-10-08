"""Change log viewer (Tkinter edition): browse, read, open and delete the logs."""
from __future__ import annotations

import os
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable, Optional

from notion_feed_reader.changelog import LogFile, list_logs
from notion_feed_reader.markdown_text import parse_markdown
from notion_feed_reader.tk_ui import theming
from notion_feed_reader.tk_ui.preview import PreviewRenderer

ALL = "All workspaces"
EMPTY = ("_No change logs yet._\n\nRefresh the workspaces (F5) or load a page or database: the first time "
         "records a starting point, later times list what changed.")


class ChangeLogWindow(tk.Toplevel):
    """Logs newest first on the left (filtered by workspace), the selected log on the right."""

    def __init__(self, master: tk.Misc, folder: Path, *, workspace: str = "", font_size: Optional[int] = None,
                 open_settings: Optional[Callable[[], None]] = None) -> None:
        super().__init__(master)
        self.title("Change logs")
        self.geometry("1180x700")
        self.minsize(640, 400)
        self.transient(master.winfo_toplevel())
        self.folder = folder
        self.logs: list[LogFile] = []
        self.shown: list[LogFile] = []
        t = theming.current()

        body = ttk.Frame(self, padding=8)
        body.pack(fill="both", expand=True)
        top = ttk.Frame(body)
        top.pack(fill="x", pady=(0, 6))
        ttk.Label(top, text="Workspace:").pack(side="left")
        self.workspace_var = tk.StringVar(value=ALL)
        self.workspace = ttk.Combobox(top, textvariable=self.workspace_var, state="readonly", width=40)
        self.workspace.pack(side="left", padx=6)
        self.workspace.bind("<<ComboboxSelected>>", lambda _e: self._fill_list())
        self.folder_label = ttk.Label(top, style="Muted.TLabel")
        self.folder_label.pack(side="left", padx=(12, 0))

        panes = ttk.PanedWindow(body, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left = ttk.Frame(panes)
        self.list = tk.Listbox(left, activestyle="none", exportselection=False, relief="flat", borderwidth=0,
                               highlightthickness=1, background=t.surface, foreground=t.text,
                               selectbackground=t.accent, selectforeground=t.accent_text,
                               highlightbackground=t.border, width=58)
        lsb = ttk.Scrollbar(left, orient="vertical", command=self.list.yview)
        hsb = ttk.Scrollbar(left, orient="horizontal", command=self.list.xview)  # long workspace/page names
        self.list.configure(yscrollcommand=lsb.set, xscrollcommand=hsb.set)
        hsb.pack(side="bottom", fill="x")
        self.list.pack(side="left", fill="both", expand=True)
        lsb.pack(side="right", fill="y")
        self.list.bind("<<ListboxSelect>>", lambda _e: self._show())
        self.list.bind("<Double-Button-1>", lambda _e: self._open())
        self.list.bind("<Return>", lambda _e: self._open())
        self.list.bind("<Delete>", lambda _e: self._delete())
        panes.add(left, weight=0)

        right = ttk.Frame(panes)
        self.text = tk.Text(right, relief="flat", borderwidth=1, highlightthickness=1, wrap="word")
        tsb = ttk.Scrollbar(right, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=tsb.set)
        self.text.pack(side="left", fill="both", expand=True)
        tsb.pack(side="right", fill="y")
        panes.add(right, weight=1)
        self.renderer = PreviewRenderer(self.text)
        self.renderer.apply_theme(t)
        if font_size:
            self.renderer.set_base_size(font_size)

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(8, 0))
        self.open_btn = ttk.Button(buttons, text="Open", command=self._open)
        self.open_btn.pack(side="left")
        ttk.Button(buttons, text="Open folder", command=self._open_folder).pack(side="left", padx=4)
        self.delete_btn = ttk.Button(buttons, text="Delete", command=self._delete)
        self.delete_btn.pack(side="left")
        ttk.Button(buttons, text="Refresh", command=self.reload).pack(side="left", padx=4)
        if open_settings:
            ttk.Button(buttons, text="Settings…", command=open_settings).pack(side="left")
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda _e: self.destroy())
        self.reload(workspace)
        self.list.focus_set()

    # ----------------------------------------------------------------- data
    def set_folder(self, folder: Path) -> None:
        self.folder = folder
        self.reload()

    def reload(self, workspace: str = "") -> None:
        keep = workspace or self.workspace_var.get()
        self.logs = list_logs(self.folder)
        self.folder_label.configure(text=f"Folder: {self.folder}")
        names = [ALL] + sorted({log.workspace_name for log in self.logs}, key=str.lower)
        self.workspace.configure(values=names)
        self.workspace_var.set(keep if keep in names else ALL)
        self._fill_list()

    def _fill_list(self) -> None:
        chosen = self.workspace_var.get()
        self.shown = [log for log in self.logs if chosen == ALL or log.workspace_name == chosen]
        self.list.delete(0, "end")
        for log in self.shown:
            self.list.insert("end", f"  {log.when:%Y-%m-%d %H:%M:%S}   {log.workspace}")
        if self.shown:
            self.list.selection_set(0)
            self.list.activate(0)
        self._show()

    def current(self) -> Optional[LogFile]:
        selected = self.list.curselection()
        return self.shown[selected[0]] if selected and selected[0] < len(self.shown) else None

    def _show(self) -> None:
        log = self.current()
        if log is None:
            self.renderer.render_blocks(parse_markdown(EMPTY, soft_breaks=True))
        else:
            try:
                self.renderer.render_blocks(parse_markdown(log.path.read_text(encoding="utf-8"), soft_breaks=True))
            except OSError as exc:
                self.renderer.clear(f"Could not read {log.path.name}: {exc}")
        state = ["!disabled"] if log else ["disabled"]
        self.open_btn.state(state)
        self.delete_btn.state(state)

    # -------------------------------------------------------------- actions
    def _open(self) -> None:
        log = self.current()
        if log:
            _open_path(log.path)

    def _open_folder(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        _open_path(self.folder)

    def _delete(self) -> None:
        log = self.current()
        if not log or not messagebox.askyesno("Change logs", f"Delete {log.path.name}?", parent=self):
            return
        index = self.list.curselection()[0]
        try:
            log.path.unlink()
        except OSError as exc:
            messagebox.showwarning("Change logs", f"Could not delete the log: {exc}", parent=self)
        self.reload()
        if self.shown:
            index = min(index, len(self.shown) - 1)
            self.list.selection_clear(0, "end")
            self.list.selection_set(index)
            self._show()


def _open_path(path: Path) -> None:
    if hasattr(os, "startfile"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        webbrowser.open(path.as_uri())
