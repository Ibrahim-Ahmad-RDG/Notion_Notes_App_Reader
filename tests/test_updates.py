"""Updates: versions, when to check, reading GitHub's answer, safe downloads, the install script, and the
notification bar in both editions. Nothing here contacts GitHub (see conftest.no_update_checks)."""
import hashlib
import zipfile
from datetime import datetime, timedelta, timezone

import pytest

from notion_feed_reader import __version__, updates
from notion_feed_reader.preferences import Preferences
from notion_feed_reader.settings_pages import PAGES

REAL_FETCH, REAL_DOWNLOAD = updates.fetch_latest, updates.download  # before conftest swaps them out
DL = updates.DOWNLOAD_PREFIX


class Resp:
    def __init__(self, status=200, data=None, body=b""):
        self.status_code, self._data, self._body = status, data, body

    def json(self):
        return self._data

    def iter_content(self, chunk_size=1):
        for i in range(0, len(self._body), 3):
            yield self._body[i:i + 3]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def release_json(version="9.0.0", digest=""):
    return {"tag_name": f"v{version}", "html_url": f"https://github.com/{updates.REPO}/releases/tag/v{version}",
            "body": "### Added\n- **Something** new", "published_at": "2026-12-01T10:00:00Z",
            "assets": [{"name": "NotionNotesReader.exe", "browser_download_url": f"{DL}v{version}/NotionNotesReader.exe",
                        "size": 6, "digest": digest},
                       {"name": f"NotionNotesReader-Qt-{version}.zip",
                        "browser_download_url": f"{DL}v{version}/NotionNotesReader-Qt-{version}.zip", "size": 9}]}


def test_versions_compare_as_numbers():
    assert updates.parse_version("v2.10.1") == (2, 10, 1) and updates.parse_version("junk") == ()
    assert updates.is_newer("2.10.0", "2.9.9") and updates.is_newer("v3", "2.99.99")
    assert not updates.is_newer("2.8.1", "2.8.1") and not updates.is_newer("2.8", "2.8.0")
    assert not updates.is_newer("2.8.0", "2.8.1") and not updates.is_newer("", "1.0.0")


def test_checks_are_due_by_the_chosen_schedule():
    now = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
    hours_ago = lambda h: (now - timedelta(hours=h)).isoformat()
    assert updates.due("startup", hours_ago(1), now) and not updates.due("never", "", now)
    assert updates.due("daily", "", now) and updates.due("daily", "not a date", now)
    assert not updates.due("daily", hours_ago(23), now) and updates.due("daily", hours_ago(25), now)
    assert not updates.due("weekly", hours_ago(24 * 6), now) and updates.due("weekly", hours_ago(24 * 8), now)
    assert updates.checked_text("") == "Not checked yet" and updates.checked_text(now.isoformat()).startswith("Last")


def test_the_latest_release_is_read_from_github():
    calls = []

    def get(url, **kw):
        calls.append((url, kw["headers"]["User-Agent"]))
        return Resp(data=release_json("9.0.0", digest="sha256:" + "ab" * 32))
    r = REAL_FETCH(get)
    assert calls == [(updates.LATEST_URL, f"NotionNotesReader/{__version__}")]  # nothing personal is sent
    assert (r.version, r.tag, r.published) == ("9.0.0", "v9.0.0", "2026-12-01")
    assert updates.asset_for(r, "tk", "win32").sha256 == "ab" * 32
    assert updates.asset_for(r, "qt", "win32").name == "NotionNotesReader-Qt-9.0.0.zip"
    for status, words in ((404, "No releases"), (403, "limiting"), (500, "500")):
        with pytest.raises(updates.UpdateError, match=words):
            REAL_FETCH(lambda *a, s=status, **k: Resp(status=s))

    def offline(*a, **k):
        import requests
        raise requests.ConnectionError("no network")
    with pytest.raises(updates.UpdateError, match="Could not reach GitHub"):
        REAL_FETCH(offline)


def test_check_says_whether_to_offer_the_new_version(monkeypatch):
    monkeypatch.setattr(updates, "fetch_latest", lambda get=None: updates.release_from_json(release_json("9.0.0")))
    assert updates.check().offer
    skipped = updates.check(skipped_version="9.0.0")
    assert skipped.newer and skipped.skipped and not skipped.offer
    monkeypatch.setattr(updates, "fetch_latest", lambda get=None: updates.release_from_json(release_json(__version__)))
    assert not updates.check().newer


def test_downloads_are_checked_and_only_come_from_this_apps_releases(tmp_path):
    body = b"NEWEXE"
    good = updates.Asset("NotionNotesReader.exe", f"{DL}v9.0.0/NotionNotesReader.exe", len(body),
                         hashlib.sha256(body).hexdigest())
    seen = []
    path = REAL_DOWNLOAD(good, tmp_path, progress=lambda d, t: seen.append((d, t)), get=lambda *a, **k: Resp(body=body))
    assert path.read_bytes() == body and seen[-1] == (6, 6) and not list(tmp_path.glob("*.part"))
    with pytest.raises(updates.UpdateError, match="not from this app"):
        REAL_DOWNLOAD(updates.Asset("x.exe", "https://example.com/x.exe", 1), tmp_path)
    bad = updates.Asset("Other.exe", good.url, len(body), "00" * 32)
    with pytest.raises(updates.UpdateError, match="checksum"):
        REAL_DOWNLOAD(bad, tmp_path, get=lambda *a, **k: Resp(body=body))
    short = updates.Asset("Short.exe", good.url, 99)
    with pytest.raises(updates.UpdateError, match="incomplete"):
        REAL_DOWNLOAD(short, tmp_path, get=lambda *a, **k: Resp(body=body))
    with pytest.raises(updates.UpdateError, match="cancelled"):
        REAL_DOWNLOAD(updates.Asset("C.exe", good.url, 6), tmp_path, get=lambda *a, **k: Resp(body=body),
                      cancelled=lambda: True)
    assert not (tmp_path / "Other.exe").exists() and not list(tmp_path.glob("*.part"))


def test_the_install_script_waits_copies_and_restarts(tmp_path):
    exe = tmp_path / "app" / "NotionNotesReader.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"old")
    new = tmp_path / "updates" / "NotionNotesReader.exe"
    new.parent.mkdir()
    new.write_bytes(b"new")
    script = updates.prepare_install(new, "tk", restart=True, executable=str(exe), pid=4242).read_text()
    assert 'PID eq 4242' in script and f'copy /y "{new}" "{exe}"' in script and f'start "" "{exe}"' in script
    quiet = updates.prepare_install(new, "tk", restart=False, executable=str(exe), pid=4242).read_text()
    assert "goto copied" in quiet and quiet.count('start ""') == 0

    # The PyQt6 folder build: the zip is unpacked and copied over the installed folder.
    qt_exe = tmp_path / "qtapp" / "NotionNotesReader-Qt.exe"
    qt_exe.parent.mkdir()
    zpath = tmp_path / "updates" / "NotionNotesReader-Qt-9.0.0.zip"
    with zipfile.ZipFile(zpath, "w") as z:
        z.writestr("NotionNotesReader-Qt/NotionNotesReader-Qt.exe", b"new")
        z.writestr("NotionNotesReader-Qt/_internal/x.dll", b"x")
    script = updates.prepare_install(zpath, "qt", restart=True, executable=str(qt_exe), pid=7).read_text()
    assert "robocopy" in script and str(qt_exe.parent) in script
    with zipfile.ZipFile(zpath, "w") as z:
        z.writestr("../evil.exe", b"x")
    with pytest.raises(updates.UpdateError, match="looks wrong"):
        updates.prepare_install(zpath, "qt", restart=True, executable=str(qt_exe), pid=7)


def test_update_settings_have_safe_defaults():
    p = Preferences()
    assert (p.update_check, p.update_action, p.update_skipped) == ("daily", "notify", "")
    odd = Preferences(update_check="hourly", update_action="explode").normalized()
    assert (odd.update_check, odd.update_action) == ("daily", "notify")
    saved = {}
    Preferences(update_check="weekly", update_action="install", update_skipped="9.0.0").save(saved.__setitem__)
    back = Preferences.load(saved.get)
    assert (back.update_check, back.update_action, back.update_skipped) == ("weekly", "install", "9.0.0")
    assert "Updates" in [name for name, _s, _i in PAGES]


def _fake_new_version(monkeypatch, version="9.0.0"):
    release = updates.release_from_json(release_json(version))
    monkeypatch.setattr(updates, "fetch_latest", lambda get=None: release)
    return release


def test_qt_update_notification_and_check(monkeypatch):
    pytest.importorskip("PyQt6")
    from PyQt6.QtCore import QCoreApplication, QSettings
    from PyQt6.QtWidgets import QApplication, QMessageBox
    # Test settings only, never the real app's (as in test_gui_smoke).
    QCoreApplication.setOrganizationName("NotionDWFeedReaderTests")
    QCoreApplication.setApplicationName("NotionDWFeedReaderTests")
    from notion_feed_reader import auth
    from notion_feed_reader.ui import updates_ui
    from notion_feed_reader.ui.main_window import MainWindow
    from tests.test_gui_smoke import _wait

    monkeypatch.setattr(auth, "save", lambda c: True)
    monkeypatch.setattr(auth, "load", lambda: None)
    monkeypatch.setattr(auth, "clear", lambda: None)
    app = QApplication.instance() or QApplication([])
    QSettings().clear()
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
    QSettings().clear()


def test_tk_update_notification_and_check(monkeypatch, tmp_path):
    from tests.conftest import new_tk_root
    from tests.test_tk_smoke import _wait
    from notion_feed_reader import auth
    from notion_feed_reader.tk_ui import app as app_module, updates_ui
    from notion_feed_reader.tk_ui.app import App
    from notion_feed_reader.tk_ui.settings import Settings

    monkeypatch.setattr(auth, "save", lambda c: True)
    monkeypatch.setattr(auth, "load", lambda: None)
    monkeypatch.setattr(auth, "clear", lambda: None)
    root = new_tk_root()
    try:
        app = App(root, Settings(tmp_path / "settings.json"))
        said = []
        monkeypatch.setattr(updates_ui.messagebox, "showinfo", lambda *a, **k: said.append(a[1]))
        _fake_new_version(monkeypatch, __version__)
        app.updater.check(manual=True)
        _wait(root, lambda: said)
        assert "latest version" in said[0] and app.prefs.update_last_check

        _fake_new_version(monkeypatch)
        app.prefs = Preferences(update_check="startup")
        app.updater.auto_check()
        _wait(root, lambda: app.update_banner.shown)
        assert "9.0.0" in app.update_banner.text.cget("text")
        assert app.update_banner.action.cget("text") == "Download"

        app.update_banner.hide()
        class SkipWindow:  # stands in for the modal update window (no grab on a headless CI desktop)
            SKIP, INSTALL, LATER = updates_ui.UpdateWindow.SKIP, updates_ui.UpdateWindow.INSTALL, 0

            def __init__(self, *_a, **_k):
                pass

            def show(self):
                return self.SKIP
        monkeypatch.setattr(updates_ui, "UpdateWindow", SkipWindow)
        app.updater.show_release()
        assert app.prefs.update_skipped == "9.0.0"
        app.updater.auto_check()
        _wait(root, lambda: not app.updater.checking)
        assert not app.update_banner.shown
        app.close()
    finally:
        try:
            root.destroy()
        except Exception:
            pass
