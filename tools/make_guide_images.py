"""Take the screenshots used in the Getting started guide.

    python tools/make_guide_images.py

Runs the Tkinter edition with invented sample data (no Notion account, nothing
read from Windows Credential Manager, change logs kept in a temporary folder) in the
Evernote style theme (the default look), and writes
notion_feed_reader/assets/guide/images/*.png. The windows are briefly shown on
screen while they are captured: don't move the mouse over them.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tkinter as tk  # noqa: E402

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtGui import QGuiApplication  # noqa: E402

from notion_feed_reader import auth  # noqa: E402
from notion_feed_reader.export import ExportOptions  # noqa: E402
from notion_feed_reader.models import Block, Entry, Feed, RichText, TreeNode  # noqa: E402

OUT = ROOT / "notion_feed_reader" / "assets" / "guide" / "images"
MAX_WIDTH = 760


class SampleSource:
    """Invented, generic sample notes (no real organisation or project)."""

    NOTES = [
        ("Version 2.4.0", "2.4.0", "2026-09-30", "Done", "## Fixes\n- **Sync** retries on timeout\n- Login page accessibility"),
        ("Version 2.3.1", "2.3.1", "2026-09-02", "Done", "**Hotfix** for the `report` export"),
        ("Version 2.3.0", "2.3.0", "2026-08-12", "Done", "New search filters"),
        ("Version 2.5.0", "2.5.0", "2026-10-21", "In progress", "Bulk upload (beta)"),
    ]
    TYPES = {"Version": "text", "Date": "date", "Status": "status", "Description": "text"}

    def permission(self, feed):
        from notion_feed_reader.notes import Permission
        return Permission(True)  # so the note editor can be shown (nothing is saved)

    def whoami(self):
        return "Alex Example <alex@example.com>"

    def list_workspaces(self):
        return [TreeNode(id="s1", title="Acme Corp", kind="workspace", is_guest=True),
                TreeNode(id="s0", title="My Workspace", kind="workspace")]

    def list_children(self, node):
        if node.id == "s0":
            return [TreeNode(id="journal", title="Meeting Notes", kind="database", has_children=False),
                    TreeNode(id="todo", title="To-do list", kind="page", has_children=False)]
        return [TreeNode(id="db", title="Release Notes", kind="database", has_children=False),
                TreeNode(id="issues", title="Known Issues", kind="database", has_children=False),
                TreeNode(id="overview", title="Project Overview", kind="page", has_children=False)]

    def __init__(self) -> None:
        self.notes = list(self.NOTES)
        self.editors = {}  # note index -> who last edited it

    def changes_made_in_notion(self) -> None:
        """Invented edits between two refreshes, for the change log screenshot."""
        self.notes[3] = ("Version 2.5.0", "2.5.0", "2026-10-21", "Done", "Bulk upload")
        self.notes.append(("Version 2.5.1", "2.5.1", "2026-10-28", "In progress", "Hotfix for bulk upload"))
        self.editors = {3: "Sam Lee", 4: "Jordan Kim"}

    def load_feed(self, target_id):
        if target_id != "db":  # the other sample databases: one unchanging note each
            title = {"issues": "Known Issues", "journal": "Meeting Notes"}.get(target_id, "Notes")
            note = Entry(id=f"{target_id}-1", title="First note", properties={}, property_types={},
                         last_edited_time=datetime(2026, 9, 1, tzinfo=timezone.utc))
            return Feed(id=target_id, title=title, entries=[note], kind="database")
        entries = []
        for n, (title, version, date, status, desc) in enumerate(self.notes):
            entries.append(Entry(
                id=f"e{n}", title=title, url=f"https://www.notion.so/{n:032x}",
                properties={"Version": version, "Date": date, "Status": status, "Description": desc},
                property_types=self.TYPES, created_time=datetime(2026, 8, 1 + n, tzinfo=timezone.utc),
                created_by=self.editors.get(n, "Alex Example"),
                last_edited_by=self.editors.get(n, "Alex Example"),
                last_edited_time=datetime(2026, 10, 8 if n in self.editors else 1, 9, n, tzinfo=timezone.utc)))
        return Feed(id="db", title="Release Notes", url="https://www.notion.so/" + "d" * 32,
                    property_names=list(self.TYPES), property_types=self.TYPES, entries=entries,
                    kind="database", workspace="Acme Corp", workspace_id="s1")

    def load_body(self, entry):
        return [Block(type="heading_2", rich_text=[RichText("What's new")]),
                Block(type="bulleted_list_item", rich_text=[RichText("Faster search")]),
                Block(type="bulleted_list_item", rich_text=[RichText("Clearer error messages")]),
                Block(type="callout", icon="💡", rich_text=[RichText("Deploy after 18:00.")])]


def frame_bounds(window: tk.Misc) -> tuple[int, int, int, int]:
    """Window rectangle including the title bar (x, y, width, height), in screen pixels."""
    hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
    r = wt.RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(ctypes.c_void_p(hwnd), 9, ctypes.byref(r), ctypes.sizeof(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def settle(root: tk.Misc, seconds: float = 0.8) -> None:
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def bring_forward(window: tk.Misc) -> None:
    """Windows may start the app minimised when another program has focus: restore and raise it."""
    top = window.winfo_toplevel()
    top.deiconify()
    if top.state() != "normal":
        top.state("normal")
    top.attributes("-topmost", True)
    top.lift()
    top.focus_force()
    settle(top, 0.6)


def capture(qapp, name: str, rect: tuple[int, int, int, int]) -> None:
    x, y, w, h = rect
    if w < 300 or h < 200:  # never overwrite a good screenshot with a minimised-window stub
        raise SystemExit(f"{name}: window is {w}x{h} (minimised or hidden?) - nothing written")
    ratio = qapp.primaryScreen().devicePixelRatio()
    image = qapp.primaryScreen().grabWindow(0, int(x / ratio), int(y / ratio), int(w / ratio), int(h / ratio)).toImage()
    if image.width() > MAX_WIDTH:
        image = image.scaledToWidth(MAX_WIDTH, Qt.TransformationMode.SmoothTransformation)
    OUT.mkdir(parents=True, exist_ok=True)
    image.save(str(OUT / f"{name}.png"))
    print("wrote", name)


def union(*rects):
    x0 = min(r[0] for r in rects)
    y0 = min(r[1] for r in rects)
    x1 = max(r[0] + r[2] for r in rects)
    y1 = max(r[1] + r[3] for r in rects)
    return x0, y0, x1 - x0, y1 - y0


def main() -> int:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    qapp = QGuiApplication(sys.argv[:1])  # only used for screen capture

    from notion_feed_reader.tk_ui import app as appmod
    from notion_feed_reader.tk_ui.dialogs import ExportDialog
    from notion_feed_reader.tk_ui.login import LoginDialog
    from notion_feed_reader.tk_ui.settings import Settings

    sample_creds = auth.Credentials(auth.MODE_SESSION, "sample", host="https://app.notion.com")
    auth.load = lambda: sample_creds  # never read the real Credential Manager
    auth.save = lambda c: True
    auth.clear = lambda: None

    scratch = Path(tempfile.mkdtemp())
    os.environ["APPDATA"] = str(scratch / "AppData")  # change-log snapshots stay out of the real app data
    settings_file = scratch / "settings.json"
    import json
    settings_file.write_text(json.dumps({"changelog_dir": str(scratch / "Change logs")}), encoding="utf-8")
    root = tk.Tk()
    appmod._apply_icon(root)
    app = appmod.App(root, Settings(settings_file))
    app.set_theme("evernote")
    root.geometry("1180x720+40+40")
    root.attributes("-topmost", True)
    source = SampleSource()
    app._activate(sample_creds, "Alex Example <alex@example.com>", source=source)
    settle(root, 1.5)
    app.load_feed("db")
    settle(root, 1.5)

    # 1) Main window: guest workspaces, table and preview.
    bring_forward(root)
    capture(qapp, "overview", frame_bounds(root))

    # 2) Filters panel and a hover preview, in the table view.
    app._set_view("table")
    settle(root)
    app._toggle_filters()
    row = app.filter_panel.rows[0]
    row.field_var.set("Status")
    row._configure(keep_op=False, clear=True)
    row.value_var.set("Done")
    settle(root)
    first = app.table.get_children()[1]
    x, y, _, _ = app.table.bbox(first, "c0")
    app.hover._pending_pos = (app.table.winfo_rootx() + x + 40, app.table.winfo_rooty() + y + 10)
    app.hover._pending = ("entry", first)
    app.hover._show_pending()
    app.hover.popup.win.attributes("-topmost", True)
    app.hover.popup.win.lift()
    settle(root, 1.2)
    capture(qapp, "filters", frame_bounds(root))
    app.hover.hide()
    app.filter_panel.clear()
    app._toggle_filters()
    app._set_view("cards")
    settle(root)

    # 2b) Editing a note in place (nothing is saved).
    first = app.table.get_children()[0]
    app.table.selection_set(first)
    settle(root, 1.0)
    app.edit_note()
    settle(root, 1.2)
    bring_forward(root)
    capture(qapp, "note_editor", frame_bounds(root))
    app.editor.dirty = False
    app._leave_editor(force=True)
    settle(root)

    # 3) Sign-in window.
    login = LoginDialog(root, app.runner, open_guide=lambda master: None)
    bring_forward(login)
    capture(qapp, "sign_in", frame_bounds(login))
    login.destroy()

    # 4) Export window.
    export = ExportDialog(root, 2, 4, ExportOptions())
    bring_forward(export)
    capture(qapp, "export", frame_bounds(export))
    export.destroy()

    # 5) Settings, Account tab.
    dialog = app.open_settings("Account")
    bring_forward(dialog)
    capture(qapp, "settings", frame_bounds(dialog))
    dialog.destroy()

    # 6) Change logs: what changed in the guest workspace between two refreshes.
    root.attributes("-topmost", False)
    settle(root, 1.5)  # the first refresh's change-log check (the starting point)
    source.changes_made_in_notion()
    app.refresh_workspaces()
    settle(root, 2.0)
    viewer = app.open_change_logs()
    viewer.geometry("1000x620+80+80")
    viewer.folder_label.configure(text=r"Folder: C:\Users\Alex\Documents\Notion Notes Reader\Change logs")
    viewer.workspace_var.set("Acme Corp (guest)")
    viewer._fill_list()
    bring_forward(viewer)
    capture(qapp, "change_logs", frame_bounds(viewer))
    viewer.destroy()

    root.destroy()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
