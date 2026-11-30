"""Headless smoke test of the PyQt6 main window with a fake Notion source."""
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PyQt6.QtWebEngineWidgets")

from PyQt6 import QtWebEngineWidgets  # noqa: E402,F401  (must precede QApplication)
from PyQt6.QtCore import QCoreApplication, QSettings, Qt, QThreadPool  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from notion_feed_reader.export import write_single  # noqa: E402
from tests.fakes import FakeSource  # noqa: E402


@pytest.fixture(scope="module")
def app():
    QCoreApplication.setOrganizationName("NotionDWFeedReaderTests")
    QCoreApplication.setApplicationName("NotionDWFeedReaderTests")
    application = QApplication.instance() or QApplication(sys.argv[:1])
    QSettings().clear()
    yield application
    QSettings().clear()
    # Tear Qt down in order (windows, then background tasks) instead of leaving it to interpreter exit,
    # where QtWebEngine sometimes crashes and takes pytest's summary with it.
    for window in QApplication.topLevelWidgets():
        window.close()
        window.deleteLater()
    for _ in range(3):
        QThreadPool.globalInstance().waitForDone(5000)
        application.processEvents()


@pytest.fixture(autouse=True)
def fresh_settings():
    """Each test starts from default settings (one test's choices, e.g. reopen last feed, must not leak)."""
    QSettings().clear()
    yield


def _wait(app, condition, timeout_ms=5000):
    from PyQt6.QtCore import QElapsedTimer
    timer = QElapsedTimer()
    timer.start()
    while not condition():
        app.processEvents()
        QThreadPool.globalInstance().waitForDone(10)
        if timer.elapsed() > timeout_ms:
            raise AssertionError("timed out")


def test_main_window_flow(app, tmp_path, monkeypatch, private_folders):
    from notion_feed_reader import auth
    from notion_feed_reader.ui.main_window import MainWindow

    # Never touch the real Windows Credential Manager from tests.
    vault = {}
    monkeypatch.setattr(auth, "save", lambda c: vault.__setitem__("c", c) or True)
    monkeypatch.setattr(auth, "load", lambda: vault.get("c"))
    monkeypatch.setattr(auth, "clear", lambda: vault.pop("c", None))

    w = MainWindow()
    assert not w.refresh_btn.isEnabled() and not w.reload_btn.isEnabled()  # not signed in yet
    creds = auth.Credentials(auth.MODE_SESSION, "x")
    w._activate(creds, "Test User", source=FakeSource())
    assert w.refresh_btn.isEnabled() and w.reload_btn.isEnabled() and not w.refresh_btn.icon().isNull()
    # Guest workspaces get their own section, opened to show what was shared; own workspaces stay below.
    _wait(app, lambda: w.guest_tree.topLevelItemCount() == 1 and "Altodata" in w.guest_tree.topLevelItem(0).text(0))
    guest = w.guest_tree.topLevelItem(0)
    assert "(guest)" in guest.text(0) and guest.isExpanded()
    _wait(app, lambda: guest.childCount() == 2 and guest.child(0).text(0).endswith("DW Release Notes"))
    assert guest.child(1).text(0).endswith("DW Overview")
    assert w.guest_refresh_btn.isEnabled() and not w.guest_refresh_btn.icon().isNull()
    # Right-click > Refresh this workspace: loads just that workspace's pages again.
    from notion_feed_reader import feed_view
    assert feed_view.refresh_label(guest.data(0, Qt.ItemDataRole.UserRole)) == "Refresh this workspace"
    from PyQt6.QtWidgets import QMenu
    shown = []
    monkeypatch.setattr(QMenu, "exec", lambda menu, *a: shown.append([x.text() for x in menu.actions()]))
    w._tree_menu(w.guest_tree.visualItemRect(guest).center(), w.guest_tree)
    assert shown[-1] == ["Refresh this workspace", "Refresh workspaces"]
    w._tree_menu(w.guest_tree.visualItemRect(guest.child(0)).center(), w.guest_tree)
    assert shown[-1][0] == "Load into the table" and shown[-1][-1] == "Refresh workspaces"
    before = guest.child(0)
    w.refresh_tree_item(guest)
    _wait(app, lambda: guest.childCount() == 2 and guest.child(0) is not before
          and guest.child(0).text(0).endswith("DW Release Notes"))
    assert guest.isExpanded()

    # Hide the sidebar (View menu, Ctrl+\ or the button by the title), remembered; Reset layout brings it back.
    from PyQt6.QtCore import QSettings
    assert not w.dock.isHidden() and not w.sidebar_btn.icon().isNull()
    w.sidebar_btn.click()
    assert w.dock.isHidden() and not w.act_sidebar.isChecked()
    assert QSettings().value("sidebar_visible", True, type=bool) is False
    assert w.sidebar_btn.toolTip().startswith("Show")
    w.note_split.setSizes([700, 500])
    w.reset_layout()
    assert not w.dock.isHidden() and w.act_sidebar.isChecked()
    assert QSettings().value("sidebar_visible", False, type=bool) is True
    assert (w.width(), w.height()) == (1400, 860)
    assert [w.tree.topLevelItem(i).text(0) for i in range(w.tree.topLevelItemCount())] == ["🏢 My workspace"]
    w._on_tree_activated(guest.child(0))  # double-click a shared database loads it
    _wait(app, lambda: w.feed is not None)
    w.feed = None  # so the wait below sees the reload finish

    w.load_feed("db")
    _wait(app, lambda: w.feed is not None)
    w.feed.title = "Stale title"
    w.reload_btn.click()  # the Reload button loads the open database again
    _wait(app, lambda: w.feed is not None and w.feed.title != "Stale title")
    assert w.proxy.rowCount() == 3
    # Default sort: newest release date first.
    assert w.proxy.visible_entries()[0].title == "Release 1.2.0"

    _wait(app, lambda: w.feed.entries[2].body_loaded)
    text = w.preview.toPlainText()
    assert "Change in Release 1.2.0" in text
    assert "Pasted heading" in text and "## Pasted" not in text and "**pasted**" not in text
    # Description field: clean text in the table cell, formatted in the preview.
    desc_col = w.model.columns.index("Description")
    newest = w.proxy.index(0, desc_col)
    assert w.proxy.data(newest) == "Fixes · Sync bug in warrant export · Login issue DW-9"
    html = w.preview.toHtml()
    assert "Sync bug in warrant export" in text and "## Fixes" not in text and "**Sync**" not in text
    assert "https://jira.example/DW-9" in html  # rendered as a link
    w.act_markdown.setChecked(False)
    assert w.proxy.data(w.proxy.index(0, desc_col)).startswith("## Fixes")
    assert "## Fixes" in w.preview.toPlainText()
    w.act_markdown.setChecked(True)
    assert w.proxy.data(w.proxy.index(0, desc_col)).startswith("Fixes")

    # Hover: table row and workspace-tree items.
    index = w.proxy.index(2, 1)
    key = w._hover_key(w.table, index)
    assert key == ("entry", w.proxy.visible_entries()[2].id)
    html = w._hover_html(key)  # starts loading the body
    _wait(app, lambda: w.proxy.visible_entries()[2].body_loaded)
    assert "Change in Release" in w._hover_html(key)
    ws_item = w.guest_tree.topLevelItem(0)
    assert "Guest workspace" in w._hover_html(w._hover_key(w.guest_tree, w.guest_tree.indexFromItem(ws_item)))
    _wait(app, lambda: ws_item.childCount() and ws_item.child(0).text(0).endswith("DW Release Notes"))
    db_key = w._hover_key(w.guest_tree, w.guest_tree.indexFromItem(ws_item.child(0)))
    assert "Double-click" in w._hover_html(db_key)
    w.hover.popup.show_at(key, html, w.mapToGlobal(w.rect().center()))
    assert w.hover.popup.isVisible()
    w.hover.hide()

    # Recent: grouped under the workspace, like the Workspaces tree.
    top = w.recent_tree.topLevelItem(0)
    assert top.text(0) == "🏢 Altodata  (guest)"
    assert top.child(0).text(0) == "🗃️ DW Release Notes" and top.child(0).text(1) == "just now"
    url = top.child(0).data(0, Qt.ItemDataRole.UserRole)
    w.recent.toggle_pin(url)
    w._save_recent()
    assert w.recent_tree.topLevelItem(0).child(0).text(0).startswith("📌")
    from notion_feed_reader.recent import RecentList
    saved = RecentList.from_json(__import__("json").loads(QSettings().value("recent_sources")))
    assert saved.items[0].pinned and saved.items[0].workspace == "Altodata"
    w._on_recent_activated(w.recent_tree.topLevelItem(0).child(0))  # reopen from the list
    _wait(app, lambda: w.feed is not None and w.proxy.rowCount() == 3)

    # Field filters.
    w.filters_btn.setChecked(True)
    row = w.filter_panel.rows[0]
    assert row.field.currentText() == "Version" and row.op.currentText() == "contains"
    row.value_widget.setText("1.2")
    assert [e.title for e in w.proxy.visible_entries()] == ["Release 1.2.0"]
    assert w.filters_btn.text() == "Filters (1)"
    row.field.setCurrentText("Release date")
    row.op.setCurrentText("is on or before")
    from PyQt6.QtCore import QDate
    row.value_widget.setDate(QDate(2026, 2, 10))
    assert [e.title for e in w.proxy.visible_entries()] == ["Release 1.1.0", "Release 1.0.0"]
    w.load_feed("db")  # filters are remembered per database
    _wait(app, lambda: w.filter_panel.rows and w.filter_panel.rows[0].value() == "2026-02-10")
    assert w.proxy.rowCount() == 2
    w.filter_panel.clear()
    assert w.proxy.rowCount() == 3

    w.filter_edit.setText("1.1")
    assert [e.title for e in w.proxy.visible_entries()] == ["Release 1.1.0"]
    w.model.set_checked(w.proxy.visible_entries(), True)
    assert w.model.checked == {"e2"}

    # Themes: palette, preview stylesheet and saved setting.
    from PyQt6.QtGui import QPalette
    from notion_feed_reader import themes
    for key, theme in themes.THEMES.items():
        w.set_theme(key)
        pal = QApplication.instance().palette()
        assert pal.color(QPalette.ColorRole.Base).name() == theme.surface
        assert pal.color(QPalette.ColorRole.Highlight).name() == theme.accent
        assert theme.code_bg in w.preview.document().defaultStyleSheet()
        assert w.theme_actions[key].isChecked()
    w.set_theme("system")
    assert QSettings().value("theme") == "system"

    # Settings dialog: values come from storage; Apply saves them and updates the window.
    from notion_feed_reader.preferences import Preferences
    from notion_feed_reader.ui.settings_dialog import SettingsDialog
    dlg = SettingsDialog(Preferences.load(w._qget), w)
    assert dlg.theme.currentData() == "system"
    dlg.theme.setCurrentIndex(dlg.theme.findData("dark"))
    dlg.font_size.setValue(14)
    dlg.hover_delay.setValue(1500)
    dlg.recent_limit.setValue(5)
    dlg.fmt.setCurrentIndex(dlg.fmt.findData("html"))
    dlg.markdown.setChecked(False)
    dlg.applied.connect(w.apply_preferences)
    dlg._apply()
    assert w.theme_manager.key == "dark" and w.theme_actions["dark"].isChecked()
    assert "body { font-size: 14pt;" in w.preview.document().defaultStyleSheet()
    assert w.hover._show_timer.interval() == 1500 and w.recent.limit == 5
    assert not w.act_markdown.isChecked() and w.export_options.fmt == "html"
    reloaded = Preferences.load(w._qget)
    assert (reloaded.theme, reloaded.recent_limit, reloaded.preview_font_size) == ("dark", 5, 14)
    dlg.set_values(Preferences())  # Restore defaults fills the form only...
    assert Preferences.load(w._qget).theme == "dark"  # ...nothing saved until Apply/OK
    dlg._apply()
    assert w.theme_manager.key == "system" and w.act_markdown.isChecked()
    dlg.deleteLater()

    # Account settings (the vault above stands in for Credential Manager).
    auth_mod = auth
    from notion_feed_reader.ui import main_window as mw
    cleared = []
    monkeypatch.setattr(mw, "clear_browser_session", lambda: cleared.append(True))
    w.creds = auth_mod.Credentials(auth_mod.MODE_SESSION, "tok", host="https://app.notion.com")
    vault["c"] = w.creds
    dlg = SettingsDialog(Preferences.load(w._qget), w, account_status=w._account_status,
                         is_signed_in=lambda: w.creds is not None, sign_in=w.sign_in, sign_out=w.sign_out)
    text = dlg.account_label.text()
    assert "Signed in as Test User" in text and "app.notion.com" in text and "Saved on this computer" in text
    assert dlg.sign_in_btn.text() == "Switch account…" and dlg.sign_out_btn.isEnabled()
    dlg.remember_sign_in.setChecked(False)          # Keep me signed in: off -> saved sign-in removed
    dlg.login_method.setCurrentIndex(dlg.login_method.findData("integration"))
    dlg.clear_browser.setChecked(False)
    dlg.applied.connect(w.apply_preferences)
    dlg._apply()
    assert "c" not in vault and w.creds is not None   # still signed in for this run
    assert not dlg.auto_sign_in.isEnabled()
    dlg.refresh_account()
    assert "Not saved" in dlg.account_label.text()

    # The sign-in window opens on the chosen method, with "keep me signed in" from the settings.
    opened = {}

    class FakeLogin:
        class DialogCode:
            Accepted = 1

        def __init__(self, parent, method, remember, **_kwargs):
            opened.update(method=method, remember=remember)
            self.credentials, self.remember_me, self.source_url, self.display_name = None, remember, "", ""

        def exec(self):
            return 0

        def deleteLater(self):
            pass

    monkeypatch.setattr(mw, "LoginDialog", FakeLogin)
    dlg._do_sign_in()
    assert opened == {"method": "integration", "remember": False}

    # Sign out from Settings: browser login kept because of the setting.
    monkeypatch.setattr(mw.QMessageBox, "question", lambda *a, **k: mw.QMessageBox.StandardButton.Yes)
    dlg._do_sign_out()
    assert w.creds is None and cleared == [] and w.feed is None
    assert dlg.account_label.text() == "Not signed in." and not dlg.sign_out_btn.isEnabled()
    assert dlg.sign_in_btn.text() == "Sign in…"
    dlg.deleteLater()
    w._activate(auth_mod.Credentials(auth_mod.MODE_SESSION, "x"), "Test User", source=FakeSource())
    w.load_feed("db")
    _wait(app, lambda: w.feed is not None)
    w.filter_edit.setText("")

    # Getting started guide: contents list, screenshots, jumping to a section.
    from notion_feed_reader.ui.guide_dialog import GuideDialog
    guide = GuideDialog(w, first_run=True)
    assert guide.toc.count() == len(guide.guide.sections) >= 10
    html = guide.browser.toHtml()
    assert html.count("<img") == 7 and "file:///" in html
    assert guide.select_section("Sign in") == 2
    assert guide.findChildren(mw.QPushButton)[0].text() == "Continue to sign in"
    guide.deleteLater()

    # First run: the guide opens before sign-in, once.
    seen = []
    monkeypatch.setattr(w, "open_guide", lambda first_run=False, **k: seen.append(("guide", first_run)))
    monkeypatch.setattr(w, "sign_in", lambda: seen.append(("sign_in",)))
    QSettings().remove("guide_shown")
    w.prefs.auto_sign_in = False
    w.start()
    w.start()
    assert seen == [("guide", True), ("sign_in",), ("sign_in",)]

    # Export window offers Word.
    from notion_feed_reader.export import ExportOptions
    from notion_feed_reader.ui.export_dialog import ExportDialog as QtExportDialog
    ed = QtExportDialog(1, 3, ExportOptions(fmt="docx"), w)
    assert ed.word.isChecked() and ed.options().fmt == "docx"
    ed.md.setChecked(True)
    assert ed.options().fmt == "markdown"
    ed.deleteLater()

    # Right-click on the table: copy title / row / link; Ctrl+C copies the selected row.
    from PyQt6.QtWidgets import QApplication as _QApp
    clip = _QApp.clipboard()
    entry = w.proxy.visible_entries()[0]
    w._copy(entry.title, "Title")
    assert clip.text() == entry.title
    w._copy_rows([entry])
    assert clip.text().split("\t")[0] == entry.title and "\n" not in clip.text()
    w._copy_rows(w.proxy.visible_entries()[:2])
    lines = clip.text().split("\n")
    assert lines[0].split("\t")[0] == "Title" and len(lines) == 3  # header + 2 rows
    w.table.selectRow(0)
    w._copy_rows()  # what Ctrl+C does
    assert clip.text().split("\t")[0] == w.proxy.visible_entries()[0].title
    assert [a.text() for a in w.table.actions()] == ["Copy row"]

    out = write_single(tmp_path / "notes.md", "markdown", w.feed.title, w.proxy.visible_entries())
    assert "## Release 1.1.0" in out.read_text(encoding="utf-8")

    # Change logs: refreshing the workspaces and loading a feed write logs (in the test's private home).
    from notion_feed_reader.changelog import default_log_dir, list_logs
    assert str(default_log_dir()).startswith(str(private_folders))
    def names():
        return {log.workspace for log in list_logs(default_log_dir())}

    def settled():  # no refresh, load or change-log check still running or waiting to be delivered
        QThreadPool.globalInstance().waitForDone(5000)
        app.processEvents()
        return w.changelog_task is None and QThreadPool.globalInstance().activeThreadCount() == 0
    _wait(app, lambda: settled() and settled() and {"Altodata (guest)", "My workspace"} <= names())
    assert "Altodata (guest) · DW Release Notes" in names()
    w.open_change_logs()
    viewer = w.changelog_dialog
    combo = [viewer.workspace.itemText(i) for i in range(viewer.workspace.count())]
    assert combo == ["All workspaces", "Altodata (guest)", "My workspace"]
    viewer.workspace.setCurrentText("My workspace")
    assert viewer.list.count() >= 1 and "My workspace" in viewer.list.item(0).text()
    assert "Change log: My workspace" in viewer.view.toPlainText()
    # A custom log folder from Settings → Change log is used straight away.
    dlg = SettingsDialog(Preferences.load(w._qget), w, view_change_logs=w.open_change_logs)
    assert [dlg.tabs.tabText(i) for i in range(dlg.tabs.count())][-3:] == ["Change log", "Offline", "Updates"]
    assert dlg.cl_enabled.isChecked() and dlg.cl_feeds.isChecked()
    dlg.cl_dir.setText(str(tmp_path / "my logs"))
    dlg.applied.connect(w.apply_preferences)
    dlg._apply()
    dlg.deleteLater()
    assert viewer.folder == tmp_path / "my logs" and viewer.list.count() == 0
    w.prefs.changelog_always = True
    w.reload_feed()
    _wait(app, lambda: viewer.list.count() == 1)
    assert viewer.list.item(0).text().endswith("Altodata (guest) · DW Release Notes")
    viewer.close()

    # Housekeeping on close: the feed on screen is cleared and not reopened; the next start is empty.
    from notion_feed_reader.feed_view import START_TITLE
    QSettings().setValue("last_source", "https://www.notion.so/left-by-an-older-version")
    assert w.feed is not None and w.proxy.rowCount() == 3
    w.close()
    assert w.feed is None and w.proxy.rowCount() == 0 and START_TITLE in w.feed_title.text()
    assert "select a feed" in w.preview.toPlainText().lower() and w.url_edit.text() == ""
    assert QSettings().value("last_source") is None
    fresh = MainWindow()
    fresh._activate(creds, "Test User", source=FakeSource())
    _wait(app, lambda: fresh.guest_tree.topLevelItemCount() == 1)
    assert fresh.feed is None and START_TITLE in fresh.feed_title.text()
    # With "Reopen what I was viewing last time" ticked, the feed is remembered and reopened.
    dlg = SettingsDialog(Preferences.load(fresh._qget), fresh)
    assert not dlg.reopen.isChecked()  # off by default
    dlg.reopen.setChecked(True)
    dlg.applied.connect(fresh.apply_preferences)
    dlg._apply()
    dlg.deleteLater()
    fresh.load_feed("db")
    _wait(app, lambda: fresh.feed is not None)
    fresh.close()
    assert fresh.feed is None and QSettings().value("last_source") == FakeSource().load_feed("db").url
    again = MainWindow()
    again._activate(creds, "Test User", source=FakeSource())
    _wait(app, lambda: again.feed is not None and again.proxy.rowCount() == 3)
    again.prefs.reopen_last_feed = False
    again.close()
    assert QSettings().value("last_source") is None
    for _ in range(3):  # let background work (change-log checks, loads) finish before the windows go
        QThreadPool.globalInstance().waitForDone(5000)
        app.processEvents()


def test_offline_start_uses_saved_copies(app, monkeypatch):
    """Signed in before, now no connection: the saved workspaces and feeds open, marked as saved copies."""
    from notion_feed_reader import auth
    from notion_feed_reader.ui.main_window import MainWindow
    from tests.test_offline import Switchable

    vault = {}
    monkeypatch.setattr(auth, "save", lambda c: vault.__setitem__("c", c) or True)
    monkeypatch.setattr(auth, "load", lambda: vault.get("c"))
    monkeypatch.setattr(auth, "clear", lambda: vault.pop("c", None))
    creds = auth.Credentials(auth.MODE_SESSION, "x")

    QSettings().setValue("reopen_last_feed", True)  # also covers reopening the last feed offline
    src = Switchable()
    w = MainWindow()
    w._activate(creds, "Alex Example", source=src)
    _wait(app, lambda: w.guest_tree.topLevelItemCount() == 1 and w.changelog_task is None)
    w.load_feed("db")
    _wait(app, lambda: w.feed is not None)
    _wait(app, lambda: w.changelog_task is None)
    w.save_for_offline()
    assert w.offline_task is not None
    _wait(app, lambda: w.offline_task is None)
    [saved] = w.offline_store.saved_feeds("Alex Example")
    assert (saved.notes, saved.contents) == (3, 3)
    w.close()

    src.online = False
    monkeypatch.setattr(auth, "make_source", lambda c: src)
    w2 = MainWindow()
    w2._connect(creds, remember=False)  # whoami fails offline...
    _wait(app, lambda: w2.creds is not None and w2.guest_tree.topLevelItemCount() == 1)  # ...saved copies open
    assert w2.offline and "Offline:" in w2.user_label.text()
    _wait(app, lambda: w2.feed is not None)  # the last feed reopens from its saved copy (found by its link)
    assert w2.feed.saved_at and w2.proxy.rowCount() == 3
    w2.feed = None
    w2.load_feed("db")
    _wait(app, lambda: w2.feed is not None)
    assert w2.feed.saved_at and "saved copy" in w2.feed_title.text() and w2.proxy.rowCount() == 3
    assert all(e.blocks for e in w2.feed.entries)  # page content saved with "Save for offline use"
    assert w2.changelog_task is None  # no change logs from saved copies
    from notion_feed_reader.ui.offline_dialog import OfflineDialog
    lib = OfflineDialog(w2.offline_store, "Alex Example", w2)
    assert lib.tree.topLevelItemCount() == 1 and lib.tree.topLevelItem(0).text(3) == "3 of 3"
    lib.deleteLater()
    src.online = True
    w2.refresh_workspaces()  # F5 reconnects
    _wait(app, lambda: not w2.offline and "Offline:" not in w2.user_label.text())
    w2.close()


def test_notes_can_be_added_and_edited_where_access_allows(app, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    from notion_feed_reader import auth
    from notion_feed_reader.ui.main_window import MainWindow
    from notion_feed_reader.ui.entries_model import ENTRY_ROLE
    from tests.fakes import WritableSource

    vault = {}
    monkeypatch.setattr(auth, "save", lambda c: vault.__setitem__("c", c) or True)
    monkeypatch.setattr(auth, "load", lambda: vault.get("c"))
    monkeypatch.setattr(auth, "clear", lambda: vault.pop("c", None))
    creds = auth.Credentials(auth.MODE_SESSION, "x")

    # Guest with "can view" access: notes can be read, not added or edited.
    w = MainWindow()
    w._activate(creds, "Alex Example", source=WritableSource(can_write=False))
    w.load_feed("db")
    _wait(app, lambda: w.feed is not None and w.feed_permission is not None)
    assert w.list_stack.currentWidget() is w.cards  # Evernote-style cards by default
    assert w.cards.selectionModel() is w.table.selectionModel()
    w.show()
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QStyleOptionViewItem
    second = w.proxy.index(1, 0)
    QTest.mouseClick(w.cards.viewport(), Qt.MouseButton.LeftButton, pos=w.cards.visualRect(second).center())
    assert w._current_entry() is w.proxy.data(second, ENTRY_ROLE)  # clicking a card opens that note
    # The tick box on a card ticks the note for export, without opening it; the buttons show in card view.
    first = w.proxy.index(0, 0)
    opt = QStyleOptionViewItem()
    opt.rect, opt.font = w.cards.visualRect(first), w.cards.font()
    QTest.mouseClick(w.cards.viewport(), Qt.MouseButton.LeftButton, pos=w.card_delegate.tick_rect(opt).center())
    first_entry = w.proxy.data(first, ENTRY_ROLE)
    assert w.model.checked == {first_entry.id} and w._current_entry() is w.proxy.data(second, ENTRY_ROLE)
    assert all(b.isVisible() for b in w.tick_buttons) and "1 ticked" in w.count_label.text()
    QTest.mouseClick(w.cards.viewport(), Qt.MouseButton.LeftButton, pos=w.card_delegate.tick_rect(opt).center())
    assert not w.model.checked
    w.cards.setCurrentIndex(second)
    w._tick_current_card()  # Space
    assert w.model.checked == {w.proxy.data(second, ENTRY_ROLE).id}
    w.model.set_checked(w.model.entries, False)
    assert w.side_name.text() == "Alex Example" and w.avatar.text() == "AE"
    assert w.side_email.isHidden()  # no email address known: no empty line
    w._show_account("Alex Example <alex@example.com>", "Signed in")
    assert w.side_name.text() == "Alex Example" and w.avatar.text() == "AE"
    assert w.side_email.text() == "alex@example.com" and not w.side_email.isHidden()
    assert not w.new_note_btn.isEnabled() and not w.edit_btn.isEnabled()
    assert "Read only" in w.access_label.text() and "can view" in w.access_label.toolTip()
    w.new_note()
    assert not w.editing
    w.close()

    # Edit access: add a note with the editor, then edit it.
    src = WritableSource()
    w = MainWindow()
    w._activate(creds, "Alex Example", source=src)
    w.load_feed("db")
    _wait(app, lambda: w.feed is not None and w.feed_permission is not None and w.changelog_task is None)
    assert w.new_note_btn.isEnabled() and w.act_new_note.isEnabled()
    w.new_note()
    assert w.editing and not w.middle.isEnabled()
    w.editor.title.setText("Release 1.3.0")
    w.editor.field_widgets["Version"].setText("1.3.0")
    w.editor.field_widgets["Release date"].setText("2026-10-28")
    w.editor.text.set_markdown("## Fixes\n\n- **Sync** retries\n- [ ] Check exports\n")
    w.editor._save()
    _wait(app, lambda: not w.editing and w.feed is not None and w.proxy.rowCount() == 4)
    [(feed_id, draft)] = src.created
    assert feed_id == "db" and draft.title == "Release 1.3.0"
    assert draft.fields["Version"] == "1.3.0" and draft.fields["Release date"] == "2026-10-28"
    assert [b.type for b in draft.blocks()] == ["heading_2", "bulleted_list_item", "to_do"]
    assert w._current_entry().title == "Release 1.3.0"  # the new note is selected after saving
    _wait(app, lambda: w._current_entry().body_loaded and w.feed_permission is not None)

    w.show()  # an open window asks before discarding changes
    w.edit_note()
    assert w.editing and w.editor.title.text() == "Release 1.3.0" and not w.editor.dirty
    w.editor.title.setText("Release 1.3.1")
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: asked.append(a) or QMessageBox.StandardButton.No)
    w._leave_editor()
    assert asked and w.editing  # unsaved changes: kept when "Discard?" is answered No
    w.editor._save()
    _wait(app, lambda: not w.editing and src.updated)
    assert src.updated[0][1].title == "Release 1.3.1"
    w._set_view("table")
    assert w.list_stack.currentWidget() is w.table and QSettings().value("note_view") == "table"
    w._set_view("cards")
    w.close()


def test_notes_can_be_managed_and_the_avatar_shows_a_picture(app, monkeypatch, tmp_path):
    from PyQt6.QtGui import QColor, QImage
    from notion_feed_reader import auth
    from notion_feed_reader.preferences import Preferences
    from notion_feed_reader.ui.main_window import MainWindow
    from notion_feed_reader.ui.manage_dialog import SetFieldDialog
    from tests.fakes import WritableSource

    vault = {}
    monkeypatch.setattr(auth, "save", lambda c: vault.__setitem__("c", c) or True)
    monkeypatch.setattr(auth, "load", lambda: vault.get("c"))
    monkeypatch.setattr(auth, "clear", lambda: vault.pop("c", None))
    photo = tmp_path / "photo.png"
    image = QImage(40, 30, QImage.Format.Format_ARGB32)
    image.fill(QColor("#cc3366"))
    image.save(str(photo))

    class PhotoSource(WritableSource):
        def profile_photo(self):
            return "https://example.com/me.png"

        def fetch_image(self, url):
            return photo.read_bytes()

    src = PhotoSource()
    w = MainWindow()
    w._activate(auth.Credentials(auth.MODE_SESSION, "x"), "Alex Example <alex@example.com>", source=src)
    w.load_feed("db")
    _wait(app, lambda: w.feed is not None and w.feed_permission is not None and w.changelog_task is None)
    # The Notion profile photo replaces the initials once it arrives; Settings can choose initials instead.
    _wait(app, lambda: w.notion_photo is not None)
    assert w.avatar.text() == "" and w.avatar.pixmap() is not None and not w.avatar.pixmap().isNull()
    w.apply_preferences(replace_prefs(w.prefs, avatar="initials"))
    assert w.avatar.text() == "AE"
    w.apply_preferences(replace_prefs(w.prefs, avatar="file", avatar_file=str(photo)))
    assert w.avatar.text() == "" and not w.avatar.pixmap().isNull()

    # Tick two notes: Delete and Set a field act on both, after asking.
    entries = list(w.model.entries)
    w.model.set_checked(entries[:2], True)
    assert w.act_delete.isEnabled() and w.act_delete.text() == "Delete 2 notes…"
    asked = []
    monkeypatch.setattr(MainWindow, "_confirm_delete", lambda self, e: asked.append(len(e)) or False)
    w.delete_notes()
    assert asked == [2] and src.deleted == []  # answered No: nothing deleted
    monkeypatch.setattr(MainWindow, "_confirm_delete", lambda self, e: True)
    w.delete_notes()
    _wait(app, lambda: len(w.model.entries) == 1)
    assert sorted(src.deleted) == sorted(e.id for e in entries[:2]) and not w.model.checked

    def fake_exec(dialog):
        dialog.field.setCurrentText("Version")
        dialog.value_widget.setText("9.9.9")
        return 1
    monkeypatch.setattr(SetFieldDialog, "exec", fake_exec)
    w.table.selectRow(0)
    w.set_field_on()
    _wait(app, lambda: src.fields_set and w.model.entries[0].properties["Version"] == "9.9.9")
    assert src.fields_set == [([entries[2].id], "Version", "9.9.9")]

    # Duplicate: a copy opens in the editor as a new note and saves as one.
    w.table.selectRow(0)
    _wait(app, lambda: w._current_entry().body_loaded)
    w.duplicate_note()
    assert w.editing and w.editor.entry is None and w.editor.title.text().endswith("(copy)")
    assert w.editor.field_widgets["Version"].text() == "9.9.9" and w.editor.dirty
    w.editor._save()
    _wait(app, lambda: not w.editing and src.created)
    [(_, draft)] = src.created
    assert draft.title.endswith("(copy)") and draft.blocks()  # the page content came along

    # The Manage notes window lists the notes and follows reloads.
    w.open_manage_notes()
    dialog = w.manage_dialog
    _wait(app, lambda: dialog.tree.topLevelItemCount() == 2)
    dialog.search.setText("(copy)")
    assert sum(not dialog.tree.topLevelItem(i).isHidden() for i in range(2)) == 1
    dialog.search.clear()
    dialog._tick_shown(True)
    assert len(dialog.chosen()) == 2 and dialog.delete_btn.text() == "Delete 2 notes…"
    assert not dialog.duplicate_btn.isEnabled()  # one note at a time
    dialog.close()
    w.close()


def replace_prefs(prefs, **changes):
    from dataclasses import replace
    return replace(prefs, **changes)


def test_about_dialog(app):
    from PyQt6.QtGui import QGuiApplication
    from notion_feed_reader import __version__
    from notion_feed_reader.ui.about_dialog import AboutDialog
    opened = []
    d = AboutDialog(None, "Alex Example <alex@example.com>", "C:/settings.ini", open_guide=lambda: opened.append(1))
    assert d.version_label.text() == f"Version {__version__} · PyQt6 edition"
    d.copy_details()
    copied = QGuiApplication.clipboard().text()
    assert "Signed in: Alex Example · alex@example.com" in copied and "Settings: C:/settings.ini" in copied
    assert d.copy_btn.text() == "Copied ✓"
    d._open_guide(lambda: opened.append(1))
    assert opened == [1]
    d.deleteLater()


def test_update_notification_and_check(app, monkeypatch):
    """Help → Check for updates and the "new version" bar (the release is faked: nothing contacts GitHub)."""
    from PyQt6.QtWidgets import QMessageBox
    from notion_feed_reader import __version__, auth
    from notion_feed_reader.preferences import Preferences
    from notion_feed_reader.ui import updates_ui
    from notion_feed_reader.ui.main_window import MainWindow
    from tests.test_updates import _fake_new_version

    monkeypatch.setattr(auth, "save", lambda c: True)
    monkeypatch.setattr(auth, "load", lambda: None)
    monkeypatch.setattr(auth, "clear", lambda: None)
    w = MainWindow()
    assert w.act_check_updates.text() == "Check for updates…" and not w.update_banner.isVisible()

    # Up to date: a manual check says so.
    _fake_new_version(monkeypatch, __version__)
    said = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: said.append(a[2])))
    w.updater.check(manual=True)
    _wait(app, lambda: said)
    assert "latest version" in said[0] and w.prefs.update_last_check

    # A newer version found by the automatic check: the bar shows it (nothing is downloaded from source).
    _fake_new_version(monkeypatch)
    w.show()
    w.prefs = Preferences(update_check="startup")
    w.updater.auto_check()
    _wait(app, lambda: w.update_banner.isVisible())
    assert "9.0.0" in w.update_banner.text.text() and w.update_banner.action.text() == "Download"

    # Skipped: the automatic check stays quiet about that version.
    w.update_banner.hide()
    monkeypatch.setattr(updates_ui.UpdateDialog, "exec", lambda self: self._done(self.SKIP))
    w.updater.show_release()
    assert w.prefs.update_skipped == "9.0.0"
    w.updater.auto_check()
    _wait(app, lambda: not w.updater.checking)
    assert not w.update_banner.isVisible()
    w.close()
