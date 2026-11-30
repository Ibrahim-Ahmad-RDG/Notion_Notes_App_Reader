"""Smoke tests for the Tkinter edition, driven with a fake Notion source."""
import json
import sys
import time
import tkinter as tk

import pytest

from tests.conftest import new_tk_root

from notion_feed_reader import auth
from notion_feed_reader.export import ExportOptions, run_export
from notion_feed_reader.tk_ui.browser_login import find_session
from tests.fakes import FakeSource


@pytest.fixture
def root():
    try:
        r = new_tk_root()
    except tk.TclError as exc:
        if sys.platform == "win32":
            raise  # Tk always ships with Python on Windows: never hide a failure as a skip
        pytest.skip(f"Tk not available (no display?): {exc}")
    r.withdraw()
    yield r
    try:
        r.destroy()
    except tk.TclError:
        pass


def _wait(root, condition, timeout=5.0):
    end = time.monotonic() + timeout
    while not condition():
        root.update()
        time.sleep(0.01)
        if time.monotonic() > end:
            raise AssertionError("timed out")


def test_tk_main_window_flow(root, tmp_path, monkeypatch, private_folders):
    from notion_feed_reader.tk_ui.app import App
    from notion_feed_reader.tk_ui.settings import Settings

    # Never touch the real Windows Credential Manager from tests.
    vault = {}
    monkeypatch.setattr(auth, "save", lambda c: vault.__setitem__("c", c) or True)
    monkeypatch.setattr(auth, "load", lambda: vault.get("c"))
    monkeypatch.setattr(auth, "clear", lambda: vault.pop("c", None))

    app = App(root, Settings(tmp_path / "settings.json"))
    assert app.refresh_btn.instate(["disabled"]) and app.reload_btn.instate(["disabled"])  # not signed in
    app._activate(auth.Credentials(auth.MODE_SESSION, "x"), "Test User", source=FakeSource())
    assert app.refresh_btn.instate(["!disabled"]) and app.reload_btn.instate(["!disabled"])
    assert app.guest_refresh_btn.instate(["!disabled"])
    assert not app.side_email.winfo_ismapped() and not app.side_email.winfo_manager()
    app._show_account("Alex Example <alex@example.com>", "Signed in")
    assert app.side_name.cget("text") == "Alex Example" and app.side_email.cget("text") == "alex@example.com"
    assert app.side_email.winfo_manager() == "pack"
    app._show_account("Test User", "Signed in")

    # Guest workspaces get their own section, opened to show what was shared; own workspaces stay below.
    gt = app.guest_tree
    _wait(root, lambda: any("Altodata" in gt.item(i, "text") for i in gt.get_children()))
    ws = gt.get_children()[0]
    assert "(guest)" in gt.item(ws, "text") and gt.item(ws, "open")
    _wait(root, lambda: [gt.item(c, "text").split("  ", 1)[-1].strip() for c in gt.get_children(ws)]
          == ["DW Release Notes", "DW Overview"])
    assert [app.ws_tree.item(i, "text").strip() for i in app.ws_tree.get_children()] == ["My workspace"]
    # Right-click > Refresh this workspace: loads just that workspace's pages again.
    shown = []

    def popup(menu, *_a):
        shown.append([menu.entrycget(i, "label") for i in range(menu.index("end") + 1)
                      if menu.type(i) == "command"])

    monkeypatch.setattr(tk.Menu, "tk_popup", popup)
    gt.see(ws)
    root.update()

    class _Click:
        widget, x_root, y_root = gt, 0, 0
        y = gt.bbox(ws)[1] + 2

    app._tree_menu(_Click())
    assert shown[-1] == ["Refresh this workspace", "Refresh workspaces"]
    before = gt.get_children(ws)
    app.refresh_tree_item(ws)
    _wait(root, lambda: len(gt.get_children(ws)) == 2 and gt.get_children(ws)[0] not in before
          and gt.item(gt.get_children(ws)[0], "text").strip().endswith("DW Release Notes"))
    assert gt.item(ws, "open") and not any(i in app.tree_nodes for i in before)

    # Hide the sidebar (View menu, Ctrl+\ or the button by the title), remembered; Reset layout brings it back.
    sidebar = str(app.sidebar_panel)
    assert sidebar in app.panes.panes()
    app.sidebar_btn.invoke()
    assert sidebar not in app.panes.panes() and app.settings.get("sidebar_visible") is False
    app.reset_layout()
    assert app.panes.panes()[0] == sidebar and app.sidebar_var.get() and app.settings.get("sidebar_visible") is True
    assert app.tree_icons[(str(app.ws_tree), app.ws_tree.get_children()[0])] == "workspace"  # drawn line icon
    db_row = gt.get_children(ws)[0]
    gt.focus(db_row)

    class _Event:
        widget = gt

    app._on_tree_activate(_Event())  # double-click a shared database loads it
    _wait(root, lambda: app.feed is not None)
    app.feed = None  # so the wait below sees the reload finish

    app.load_feed("db")
    _wait(root, lambda: app.feed is not None)
    # Newest release date first by default.
    assert [e.title for e in app.shown] == ["Release 1.2.0", "Release 1.1.0", "Release 1.0.0"]
    assert app.table.heading("c2", "text").endswith("▼")

    # Preview loads the body in the background and renders it.
    _wait(root, lambda: app.feed.entries[2].body_loaded)
    root.update()
    text = app.preview.get("1.0", "end")
    for expected in ("Release 1.2.0", "Version:", "Change in Release 1.2.0", "•", "◦", "1.", "2.",
                     "☑", "SELECT 1;", "Ticket", "DW-1", "💡", "Pasted heading", "pasted bullet"):
        assert expected in text, expected
    # Pasted Markdown is formatted, not shown literally.
    assert "## Pasted" not in text and "**pasted**" not in text
    # The Description field: clean one-line text in the table, formatted in the preview.
    assert app.table.set("e3", "c3") == "Fixes · Sync bug in warrant export · Login issue DW-9"
    assert app.table.set("e2", "c3") == "Hotfix for the auth service"
    assert "Fixes" in text and "Sync bug in warrant export" in text and "DW-9" in text
    assert "## Fixes" not in text and "**Sync**" not in text and "](https" not in text
    sync_tags = app.preview.tag_names(app.preview.search("Sync", "1.0"))
    assert any(t.startswith("font_") and t.split("_")[2][0] == "1" for t in sync_tags)  # bold
    app.markdown_var.set(False)
    app._on_markdown_toggled()
    assert "## Pasted heading" in app.preview.get("1.0", "end")
    assert "## Fixes" in app.preview.get("1.0", "end")
    assert app.table.set("e3", "c3").startswith("## Fixes")
    app.markdown_var.set(True)
    app._on_markdown_toggled()

    # Hover popup over a release note and over a workspace-tree page.
    app.hover._pending_pos = (100, 100)
    app.hover._pending = ("entry", "e1")
    app.hover._show_pending()
    _wait(root, lambda: app.feed.entries[0].body_loaded)
    root.update()
    assert app.hover.popup.visible and app.hover.popup.key == ("entry", "e1")
    assert "Change in Release 1.0.0" in app.hover.popup.text.get("1.0", "end")
    app.hover.hide()
    db_iid = next(i for i, n in app.tree_nodes.items() if n.kind == "database")
    entry, _ = app._hover_content(("node", db_iid))
    assert "Double-click" in entry.blocks[0].rich_text[0].text
    ws_iid = next(i for i, n in app.tree_nodes.items() if n.kind == "workspace" and n.is_guest)
    entry, _ = app._hover_content(("node", ws_iid))
    assert "Guest workspace" in entry.blocks[0].rich_text[0].text

    # Filtering and ticking.
    app.filter_var.set("1.1")
    assert [e.title for e in app.shown] == ["Release 1.1.0"]
    app._set_ticks(app.shown, True)
    assert app.checked == {"e2"} and app.table.set("e2", "tick") == "☑"
    app.filter_var.set("")
    assert len(app.shown) == 3

    # Field filters: open the panel, filter by Version, then by Release date.
    app._toggle_filters()
    row = app.filter_panel.rows[0]
    assert row.field_var.get() == "Version" and row.op_var.get() == "contains"
    row.value_var.set("1.1")
    assert [e.title for e in app.shown] == ["Release 1.1.0"]
    assert app.filters_btn.cget("text").strip().startswith("Filters (1)")
    row.field_var.set("Release date")
    row._configure(keep_op=False, clear=True)
    row.op_var.set("is on or after")
    row._configure(keep_op=True)
    row.value_var.set("2026-02")          # incomplete date is ignored, not an error
    assert len(app.shown) == 3
    row.value_var.set("2026-02-01")
    assert [e.title for e in app.shown] == ["Release 1.2.0", "Release 1.1.0"]
    # Filters are remembered per database and restored on reload.
    app.load_feed("db")
    _wait(root, lambda: app.filter_panel.rows and app.filter_panel.rows[0].value_var.get() == "2026-02-01")
    assert len(app.shown) == 2
    app.filter_panel.clear()
    assert len(app.shown) == 3

    # Sorting by Version ascending.
    app._sort_by(1)
    assert [e.properties["Version"] for e in app.shown] == ["1.0.0", "1.1.0", "1.2.0"]

    # Themes: every theme restyles the widgets, preview and hover popup; the choice is saved.
    from tkinter import ttk
    from notion_feed_reader import themes
    style = ttk.Style(root)
    for key, theme in themes.THEMES.items():
        app.set_theme(key)
        assert style.lookup("Treeview", "background") == theme.surface
        assert style.lookup("Muted.TLabel", "foreground") == theme.muted
        assert str(app.preview.cget("background")) == theme.surface
        assert str(app.preview.tag_cget("link", "foreground")) == theme.link
        assert str(app.table.tag_configure("odd", "background")) == theme.alt_row
        assert str(app.hover.popup.text.cget("background")) == theme.surface
    assert style.theme_use() == "clam"
    app.set_theme("light")
    app.set_theme("system")
    assert app.settings.get("theme") == "system"

    # Settings dialog: values come from storage; Apply saves them and updates the window.
    from notion_feed_reader.preferences import Preferences
    from notion_feed_reader.tk_ui.settings_dialog import SettingsDialog
    dlg = SettingsDialog(root, Preferences.load(app.settings.get), app.apply_preferences)
    assert dlg.values().theme == "system"
    dlg.v["theme"].set("Ocean")
    dlg.v["font_size"].set(14)
    dlg.v["hover_delay"].set(5)            # out of range: corrected to the minimum
    dlg.v["fmt"].set("HTML (.html)")
    dlg._apply()
    assert app.theme_var.get() == "ocean" and style.lookup("Treeview", "background") == themes.OCEAN.surface
    assert app.renderer.size == 14 and app.hover.popup.renderer.size == 14
    assert app.hover.delay_ms == 200 and dlg.v["hover_delay"].get() == 200
    assert app.export_options.fmt == "html"
    saved = Preferences.load(app.settings.get)
    assert (saved.theme, saved.preview_font_size) == ("ocean", 14)
    dlg.set_values(Preferences())
    assert Preferences.load(app.settings.get).theme == "ocean"  # Restore defaults saves nothing by itself
    dlg._ok()
    assert app.theme_var.get() == "system" and app.renderer.size == 10

    # Account tab: status, keep-me-signed-in, default sign-in method, sign out keeps the browser login.
    from notion_feed_reader.tk_ui import app as app_module
    cleared = []
    monkeypatch.setattr(app_module, "clear_browser_session", lambda: cleared.append(True))
    app.creds = auth.Credentials(auth.MODE_SESSION, "tok", host="https://app.notion.com")
    vault["c"] = app.creds
    dlg = app.open_settings("Account")
    assert dlg.notebook.tab(dlg.notebook.select(), "text") == "Account"
    text = dlg.account_label.cget("text")
    assert "Signed in as Test User" in text and "app.notion.com" in text and "Saved on this computer" in text
    assert dlg.sign_in_btn.cget("text") == "Switch account…"
    dlg.v["remember_sign_in"].set(False)
    dlg._sync_remember()
    assert dlg.auto_box.instate(["disabled"])
    dlg.v["login_method"].set("Session token (token_v2)")
    dlg.v["clear_browser"].set(False)
    dlg._apply()
    assert "c" not in vault and app.creds is not None
    assert app.prefs.login_method == "session_token" and not app.prefs.remember_sign_in

    opened = {}

    class FakeLogin:
        def __init__(self, master, runner, method, remember, **_kwargs):
            opened.update(method=method, remember=remember)
            self.remember_me, self.display_name = remember, ""

        def show(self):
            return None

    monkeypatch.setattr(app_module, "LoginDialog", FakeLogin)
    dlg._do_sign_in()
    assert opened == {"method": "session_token", "remember": False}
    monkeypatch.setattr(app_module.messagebox, "askyesno", lambda *a, **k: True)
    dlg._do_sign_out()
    assert app.creds is None and cleared == [] and app.feed is None
    assert dlg.account_label.cget("text") == "Not signed in." and dlg.sign_out_btn.instate(["disabled"])
    dlg.destroy()
    app._activate(auth.Credentials(auth.MODE_SESSION, "x"), "Test User", source=FakeSource())
    app.load_feed("db")
    _wait(root, lambda: app.feed is not None)
    app.feed.title = "Stale title"
    app.reload_btn.invoke()  # the Reload button loads the open database again
    _wait(root, lambda: app.feed is not None and app.feed.title != "Stale title")

    # Getting started guide: contents list, screenshots shown as images, jump to a section, first run.
    guide = app.open_guide()
    assert guide.toc.size() == len(guide.guide.sections) >= 10
    assert len(guide.renderer._images) == 7 and guide.text.image_names()
    guide.select_section("Export")
    assert guide.toc.get(guide.toc.curselection()[0]).strip() == "Step 7: Export to Markdown, HTML or Word"
    guide.destroy()
    seen = []
    monkeypatch.setattr(app, "open_guide", lambda first_run=False, **k: seen.append(("guide", first_run)))
    monkeypatch.setattr(app, "sign_in", lambda: seen.append(("sign_in",)))
    app.prefs.auto_sign_in = False
    app.start()
    app.start()
    assert seen == [("guide", True), ("sign_in",), ("sign_in",)]
    assert app.settings.get("guide_shown") is True

    # Right-click edit menu: editable entry, password entry and read-only text.
    from tkinter import ttk as _ttk
    from notion_feed_reader.tk_ui import edit_menu
    box = _ttk.Entry(root)
    box.insert(0, "hello world")
    box.selection_range(0, 5)
    labels = {label: on for label, on, _ in edit_menu.actions(box) if label}
    assert labels == {"Cut": True, "Copy": True, "Paste": labels["Paste"], "Delete": True, "Select All": True}
    edit_menu.cut(box)
    assert box.get() == " world" and root.clipboard_get() == "hello"
    box.icursor("end")
    edit_menu.paste(box)
    assert box.get() == " worldhello"
    edit_menu.select_all(box)
    assert box.selection_get() == " worldhello"
    secret = _ttk.Entry(root, show="•")
    secret.insert(0, "token")
    secret.selection_range(0, "end")
    sl = {label: on for label, on, _ in edit_menu.actions(secret) if label}
    assert sl["Copy"] is False and sl["Cut"] is False and sl["Paste"] is True
    edit_menu.copy(secret)
    assert root.clipboard_get() == "hello"  # unchanged: the token was not copied
    # Read-only preview text: Copy and Select All only.
    app.preview.focus_set()
    edit_menu.select_all(app.preview)
    pl = [label for label, _, _ in edit_menu.actions(app.preview) if label]
    assert pl == ["Copy", "Select All"]
    edit_menu.copy(app.preview)
    assert root.clipboard_get().startswith(app.preview.get("1.0", "1.end"))
    box.destroy()
    secret.destroy()

    # Export window offers Word.
    from notion_feed_reader.export import ExportOptions
    from notion_feed_reader.tk_ui.dialogs import ExportDialog as TkExportDialog
    ed = TkExportDialog(root, 1, 3, ExportOptions(fmt="docx"))
    assert ed.fmt.get() == "docx"
    ed._ok()
    assert ed.result.fmt == "docx"

    # Right-click on the table: copy title / row; Ctrl+C copies the selected row.
    first = app.table.get_children()[0]
    entry = app._entry(first)
    app.table.selection_set(first)
    app._copy_rows()
    assert root.clipboard_get().split("\t")[0] == entry.title and "\n" not in root.clipboard_get()
    app._copy_rows(list(app.shown))
    assert root.clipboard_get().split("\n")[0].startswith("Title\t")

    # Recent: grouped under the workspace (like the Workspaces tree), saved, reopenable, pinnable.
    saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert saved["recent_sources"][0]["title"] == "DW Release Notes"
    assert saved["recent_sources"][0]["workspace"] == "Altodata" and saved["recent_sources"][0]["is_guest"]
    ws_row = app.recent_tree.get_children()[0]
    assert app.recent_tree.item(ws_row, "text").strip() == "Altodata  (guest)"
    assert app.tree_icons[(str(app.recent_tree), ws_row)] == "workspace"  # drawn line icons, not emoji
    item_row = app.recent_tree.get_children(ws_row)[0]
    assert app.recent_tree.item(item_row, "text").strip() == "DW Release Notes"
    assert app.tree_icons[(str(app.recent_tree), item_row)] == "database" and app.recent_tree.item(item_row, "image")
    assert app.recent_tree.set(item_row, "when") == "just now"
    url = app.recent_urls[item_row]
    app.recent.toggle_pin(url)
    app._save_recent()
    item_row = app.recent_tree.get_children(app.recent_tree.get_children()[0])[0]
    assert app.tree_icons[(str(app.recent_tree), item_row)] == "pin"
    app.feed = None
    app.recent_tree.focus(item_row)
    app._on_recent_activate()
    _wait(root, lambda: app.feed is not None)
    app.recent.remove(url)
    app._save_recent()
    assert "appear here" in app.recent_tree.item(app.recent_tree.get_children()[0], "text")

    # Change logs: refreshing the workspaces and loading a feed write logs (in the test's private home).
    import threading
    from notion_feed_reader.changelog import default_log_dir, list_logs
    assert str(default_log_dir()).startswith(str(private_folders))

    def names():
        return {log.workspace for log in list_logs(default_log_dir())}
    _wait(root, lambda: app.changelog_task is None and threading.active_count() == 1
          and {"Altodata (guest)", "My workspace", "Altodata (guest) · DW Release Notes"} <= names())
    viewer = app.open_change_logs()
    assert list(viewer.workspace.cget("values")) == ["All workspaces", "Altodata (guest)", "My workspace"]
    viewer.workspace_var.set("My workspace")
    viewer._fill_list()
    assert viewer.list.size() >= 1 and viewer.list.get(0).endswith("My workspace")
    assert "Change log: My workspace" in viewer.text.get("1.0", "end")
    assert app.open_change_logs() is viewer  # one window, brought to the front
    # Settings → Change log: a custom folder is used straight away.
    from notion_feed_reader.preferences import Preferences
    from notion_feed_reader.tk_ui.settings_dialog import SettingsDialog
    dlg = SettingsDialog(root, Preferences.load(app.settings.get), app.apply_preferences,
                         view_change_logs=app.open_change_logs)
    assert [dlg.notebook.tab(i, "text") for i in range(dlg.notebook.index("end"))][-3:] == ["Change log", "Offline", "Updates"]
    assert dlg.v["cl_enabled"].get() and dlg.v["cl_feeds"].get()
    dlg.v["cl_dir"].set(str(tmp_path / "my logs"))
    dlg._ok()
    assert app.settings.get("changelog_dir") == str(tmp_path / "my logs")
    assert viewer.folder == tmp_path / "my logs" and viewer.list.size() == 0
    app.prefs.changelog_always = True
    app.reload_feed()
    # A workspace check started earlier may also log here; wait for the feed's own log.
    _wait(root, lambda: any(viewer.list.get(i).endswith("Altodata (guest) · DW Release Notes")
                            for i in range(viewer.list.size())))
    viewer.destroy()

    # Housekeeping on close: the feed on screen is cleared and not reopened; the next start is empty.
    from notion_feed_reader.feed_view import START_TITLE
    app.settings.set("last_source", "https://www.notion.so/left-by-an-older-version")
    assert app.feed is not None
    app.housekeeping()
    assert app.feed is None and app.feed_title.cget("text") == START_TITLE
    assert not app.table.get_children() and not app.checked
    assert "Recent" in app.preview.get("1.0", "end")  # the start hint
    saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert "last_source" not in saved
    # With "Reopen what I was viewing last time" ticked, the feed is remembered and reopened.
    app.prefs.reopen_last_feed = True
    app.load_feed("db")
    _wait(root, lambda: app.feed is not None)
    url = app.feed.url
    app.housekeeping()
    assert app.feed is None and app.settings.get("last_source") == url
    app._activate(auth.Credentials(auth.MODE_SESSION, "x"), "Test User", source=FakeSource())
    _wait(root, lambda: app.feed is not None and len(app.shown) == 3)
    app.close()


def test_tk_offline_start_uses_saved_copies(root, tmp_path, monkeypatch):
    from notion_feed_reader.tk_ui import app as app_module
    from notion_feed_reader.tk_ui.app import App
    from notion_feed_reader.tk_ui.offline_window import OfflineWindow
    from notion_feed_reader.tk_ui.settings import Settings
    from tests.test_offline import Switchable

    vault = {}
    monkeypatch.setattr(auth, "save", lambda c: vault.__setitem__("c", c) or True)
    monkeypatch.setattr(auth, "load", lambda: vault.get("c"))
    monkeypatch.setattr(auth, "clear", lambda: vault.pop("c", None))
    boxes = []
    monkeypatch.setattr(app_module.messagebox, "showinfo", lambda *a, **k: boxes.append(a))
    monkeypatch.setattr(app_module.messagebox, "showwarning", lambda *a, **k: boxes.append(a))
    creds = auth.Credentials(auth.MODE_SESSION, "x")

    src = Switchable()
    app = App(root, Settings(tmp_path / "settings.json"))
    app._activate(creds, "Alex Example", source=src)
    _wait(root, lambda: app.guest_tree.get_children() and app.changelog_task is None)
    app.load_feed("db")
    _wait(root, lambda: app.feed is not None)
    app.save_for_offline()
    _wait(root, lambda: app.offline_task is None)
    [saved] = app.offline_store.saved_feeds("Alex Example")
    assert (saved.notes, saved.contents) == (3, 3)

    # Next start without a connection: the saved copies open.
    app._reset_view()
    app.creds = None
    src.online = False
    monkeypatch.setattr(auth, "make_source", lambda c: src)
    app._connect(creds)
    _wait(root, lambda: app.creds is not None and app.guest_tree.get_children()
          and "Altodata" in app.guest_tree.item(app.guest_tree.get_children()[0], "text"))
    assert app.offline and "Offline:" in app.user_label.cget("text")
    app.load_feed("db")
    _wait(root, lambda: app.feed is not None)
    assert app.feed.saved_at and "saved copy" in app.feed_title.cget("text") and len(app.shown) == 3
    assert all(e.blocks for e in app.feed.entries) and app.changelog_task is None
    lib = app.open_offline_library()
    assert isinstance(lib, OfflineWindow) and len(lib.tree.get_children()) == 1
    assert lib.tree.item(lib.tree.get_children()[0], "values")[3] == "3 of 3"
    lib.destroy()
    src.online = True
    app.refresh_workspaces()  # F5 reconnects
    _wait(root, lambda: not app.offline and "Offline:" not in app.user_label.cget("text"))
    assert boxes == []
    app.close()


def test_run_export_downloads_missing_bodies_and_can_cancel(tmp_path):
    src = FakeSource()
    feed = src.load_feed("db")
    events = []
    paths = run_export(src, feed, feed.entries, ExportOptions(fmt="html", per_entry=True), tmp_path / "out",
                       progress=lambda d, t, s: events.append((d, t)))
    assert [p.name for p in paths][0] == "index.html" and len(paths) == 4
    assert all(e.body_loaded for e in feed.entries)
    assert events[-1] == (3, 3)

    feed2 = src.load_feed("db")
    assert run_export(src, feed2, feed2.entries, ExportOptions(), tmp_path / "x.md", cancelled=lambda: True) is None

    feed3 = src.load_feed("db")
    md = run_export(src, feed3, feed3.entries, ExportOptions(include_body=False), tmp_path / "y.md")[0]
    assert "Change in" not in md.read_text(encoding="utf-8")
    assert not any(e.body_loaded for e in feed3.entries)


class _Morsel(dict):
    def __init__(self, value, domain):
        super().__init__(domain=domain)
        self.value = value


def test_find_session_in_webview_cookies():
    jars = [
        {"__cf_bm": _Morsel("x", ".notion.com")},
        {"token_v2": _Morsel("tok", ".notion.com")},
        {"notion_user_id": _Morsel("u1", ".notion.com")},
        {"token_v2": _Morsel("other", ".example.com")},
    ]
    assert find_session(jars) == {"token": "tok", "host": "https://app.notion.com", "user_id": "u1"}
    assert find_session([{"notion_user_id": _Morsel("u1", ".notion.com")}]) == {}


def test_tk_notes_can_be_added_and_edited_where_access_allows(root, tmp_path, monkeypatch):
    from notion_feed_reader.tk_ui import app as app_module
    from notion_feed_reader.tk_ui.app import App
    from notion_feed_reader.tk_ui.settings import Settings
    from tests.fakes import WritableSource

    vault = {}
    monkeypatch.setattr(auth, "save", lambda c: vault.__setitem__("c", c) or True)
    monkeypatch.setattr(auth, "load", lambda: vault.get("c"))
    monkeypatch.setattr(auth, "clear", lambda: vault.pop("c", None))
    boxes = []
    monkeypatch.setattr(app_module.messagebox, "showwarning", lambda *a, **k: boxes.append(a))
    creds = auth.Credentials(auth.MODE_SESSION, "x")

    # "Can view" access: read only.
    app = App(root, Settings(tmp_path / "settings.json"))
    app._activate(creds, "Alex Example", source=WritableSource(can_write=False))
    app.load_feed("db")
    _wait(root, lambda: app.feed is not None and app.feed_permission is not None)
    assert app.cards.winfo_manager() == "pack" and len(app.cards.items) == 3  # cards by default
    assert "disabled" in app.new_note_btn.state() and "disabled" in app.edit_btn.state()
    assert app.access_label.cget("text").strip() == "Read only" and app.access_label.cget("image")
    assert "can view" in app.access_reason
    app.new_note()
    assert not app.editing

    # Edit access: add a note, then edit it.
    src = WritableSource()
    app._clear_feed()
    app._activate(creds, "Alex Example", source=src)
    app.load_feed("db")
    _wait(root, lambda: app.feed is not None and app.feed_permission is not None and app.feed_permission.can_write)
    app._on_card_select(app.cards.items[1][0])  # clicking a card selects that note
    assert app._current_entry().id == app.cards.items[1][0]
    # The tick box on a card ticks the note for export, without opening it; the buttons show in card view.
    root.update()
    app.cards.redraw()
    first = app.cards.items[0][0]
    x0, y0, x1, y1 = app.cards.boxes[first]
    click = type("E", (), {"x": (x0 + x1) // 2, "y": (y0 + y1) // 2})()
    app.cards._click(click)
    assert app.checked == {first} and app._current_entry().id == app.cards.items[1][0]
    assert all(b.winfo_manager() == "pack" for b in app.tick_buttons)
    assert "1 ticked" in app.count_label.cget("text")
    app.cards._tick_selected()  # Space on the selected card
    assert app.checked == {first, app.cards.items[1][0]}
    app._set_ticks(app.feed.entries, False)
    app.new_note()
    assert app.editing and app.editor.winfo_manager() == "pack"
    app.editor.title_var.set("Release 1.3.0")
    app.editor.field_vars["Version"].set("1.3.0")
    app.editor.text.set_markdown("## Fixes\n\n- **Sync** retries\n- [ ] Check exports\n")
    app.editor._save()
    _wait(root, lambda: not app.editing and app.feed is not None and len(app.shown) == 4)
    [(feed_id, draft)] = src.created
    assert draft.title == "Release 1.3.0" and draft.fields["Version"] == "1.3.0"
    assert [b.type for b in draft.blocks()] == ["heading_2", "bulleted_list_item", "to_do"]
    assert app._current_entry().title == "Release 1.3.0"  # selected after saving
    _wait(root, lambda: app._current_entry().body_loaded and app.feed_permission is not None)
    app.edit_note()
    assert app.editing and app.editor.title_var.get() == "Release 1.3.0" and not app.editor.dirty
    app.editor.title_var.set("Release 1.3.1")
    monkeypatch.setattr(app_module.messagebox, "askyesno", lambda *a, **k: False)
    app._leave_editor()
    assert app.editing  # "Discard the changes?" answered No
    app.editor._save()
    _wait(root, lambda: not app.editing and src.updated)
    assert src.updated[0][1].title == "Release 1.3.1" and boxes == []
    app._set_view("table")
    assert app.table_frame.winfo_manager() == "pack" and app.settings.get("note_view") == "table"
    app._set_view("cards")
    app.close()


def test_tk_notes_can_be_managed_and_the_avatar_shows_a_picture(root, tmp_path, monkeypatch):
    from dataclasses import replace
    from notion_feed_reader.tk_ui import app as app_module
    from notion_feed_reader.tk_ui.app import App
    from notion_feed_reader.tk_ui.manage_window import SetFieldDialog
    from notion_feed_reader.tk_ui.settings import Settings
    from tests.fakes import WritableSource
    PIL = pytest.importorskip("PIL.Image")

    vault = {}
    monkeypatch.setattr(auth, "save", lambda c: vault.__setitem__("c", c) or True)
    monkeypatch.setattr(auth, "load", lambda: vault.get("c"))
    monkeypatch.setattr(auth, "clear", lambda: vault.pop("c", None))
    photo = tmp_path / "photo.png"
    PIL.new("RGB", (40, 30), "#cc3366").save(photo)

    class PhotoSource(WritableSource):
        def profile_photo(self):
            return "https://example.com/me.png"

        def fetch_image(self, url):
            return photo.read_bytes()

    src = PhotoSource()
    app = App(root, Settings(tmp_path / "settings.json"))
    app._activate(auth.Credentials(auth.MODE_SESSION, "x"), "Alex Example <alex@example.com>", source=src)
    app.load_feed("db")
    _wait(root, lambda: app.feed is not None and app.feed_permission is not None and app.feed_permission.can_write)

    # The Notion profile photo replaces the initials once it arrives; Settings can choose initials instead.
    _wait(root, lambda: app.notion_photo is not None)
    kinds = lambda: {app.avatar.type(i) for i in app.avatar.find_all()}  # noqa: E731
    assert kinds() == {"image"}
    app.apply_preferences(replace(app.prefs, avatar="initials"))
    assert kinds() == {"oval", "text"}
    app.apply_preferences(replace(app.prefs, avatar="file", avatar_file=str(photo)))
    assert kinds() == {"image"}

    # Tick two notes: Delete and Set a field act on both, after asking.
    entries = list(app.feed.entries)
    app._set_ticks(entries[:2], True)
    asked = []
    monkeypatch.setattr(App, "_confirm_delete", lambda self, e: asked.append(len(e)) or False)
    app.delete_notes()
    assert asked == [2] and src.deleted == []  # answered No: nothing deleted
    monkeypatch.setattr(App, "_confirm_delete", lambda self, e: True)
    app.delete_notes()
    _wait(root, lambda: len(app.feed.entries) == 1)
    assert sorted(src.deleted) == sorted(e.id for e in entries[:2]) and not app.checked

    monkeypatch.setattr(SetFieldDialog, "show", lambda self: ("Version", "9.9.9"))
    app.table.selection_set(app.table.get_children()[0])
    app.set_field_on()
    _wait(root, lambda: src.fields_set and app.feed.entries[0].properties["Version"] == "9.9.9")
    assert src.fields_set == [([entries[2].id], "Version", "9.9.9")]

    # Duplicate: a copy opens in the editor as a new note and saves as one.
    first = app.table.get_children()[0]
    app.table.selection_set(first)
    _wait(root, lambda: app._current_entry().body_loaded)
    app.duplicate_note()
    assert app.editing and app.editor.entry is None and app.editor.title_var.get().endswith("(copy)")
    assert app.editor.field_vars["Version"].get() == "9.9.9" and app.editor.dirty
    app.editor._save()
    _wait(root, lambda: not app.editing and src.created)
    [(_, draft)] = src.created
    assert draft.title.endswith("(copy)") and draft.blocks()

    # The Manage notes window lists the notes, searches, and follows reloads.
    window = app.open_manage_notes()
    _wait(root, lambda: len(window.tree.get_children()) == 2)
    window.search_var.set("(copy)")
    assert len(window.tree.get_children()) == 1
    window.search_var.set("")
    window._tick_shown(True)
    assert len(window.chosen()) == 2 and window.delete_btn.cget("text") == "Delete 2 notes…"
    assert window.duplicate_btn.instate(["disabled"])  # one note at a time
    window.destroy()

    # A set-field dialog checks the value before closing.
    dialog = SetFieldDialog(root, app.feed, 2)
    dialog.field_var.set("Release date")
    dialog.value_var.set("tomorrow")
    dialog._ok()
    assert dialog.result is None and "YYYY-MM-DD" in dialog.error.cget("text")
    dialog.value_var.set("2026-10-30")
    dialog._ok()
    assert dialog.result == ("Release date", "2026-10-30")


def test_about_window():
    from tests.conftest import new_tk_root
    from notion_feed_reader import __version__, themes
    from notion_feed_reader.tk_ui import theming
    from notion_feed_reader.tk_ui.about_window import AboutWindow
    from notion_feed_reader.tk_ui.icons import Icons
    root = new_tk_root()
    try:
        icons = Icons(root)
        icons.refresh(themes.DARK)
        theming.apply(root, themes.DARK)
        w = AboutWindow(root, "", "C:/settings.json", icons)
        assert w.version_label.cget("text") == f"Version {__version__} · Tkinter edition"
        w.copy_details()
        copied = root.clipboard_get()
        assert "Signed in: Not signed in" in copied and copied.startswith("Notion Notes Reader Version")
        w.destroy()
    finally:
        root.destroy()
