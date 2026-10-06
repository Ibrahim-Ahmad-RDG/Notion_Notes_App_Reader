"""Headless smoke test of the PyQt6 main window with a fake Notion source."""
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PyQt6.QtWebEngineWidgets")

from PyQt6 import QtWebEngineWidgets  # noqa: E402,F401  (must precede QApplication)
from PyQt6.QtCore import QCoreApplication, QSettings, QThreadPool  # noqa: E402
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


def _wait(app, condition, timeout_ms=5000):
    from PyQt6.QtCore import QElapsedTimer
    timer = QElapsedTimer()
    timer.start()
    while not condition():
        app.processEvents()
        QThreadPool.globalInstance().waitForDone(10)
        if timer.elapsed() > timeout_ms:
            raise AssertionError("timed out")


def test_main_window_flow(app, tmp_path):
    from notion_feed_reader import auth
    from notion_feed_reader.ui.main_window import MainWindow

    w = MainWindow()
    creds = auth.Credentials(auth.MODE_SESSION, "x")
    w._activate(creds, "Test User", source=FakeSource(), load_last=False)
    _wait(app, lambda: w.tree.topLevelItemCount() == 1 and "Altodata" in w.tree.topLevelItem(0).text(0))
    assert "(guest)" in w.tree.topLevelItem(0).text(0)

    w.load_feed("db")
    _wait(app, lambda: w.feed is not None)
    assert w.proxy.rowCount() == 3
    # Default sort: newest release date first.
    assert w.proxy.visible_entries()[0].title == "Release 1.2.0"

    _wait(app, lambda: w.feed.entries[2].body_loaded)
    assert "Change in Release 1.2.0" in w.preview.toPlainText()

    w.filter_edit.setText("1.1")
    assert [e.title for e in w.proxy.visible_entries()] == ["Release 1.1.0"]
    w.model.set_checked(w.proxy.visible_entries(), True)
    assert w.model.checked == {"e2"}

    out = write_single(tmp_path / "notes.md", "markdown", w.feed.title, w.proxy.visible_entries())
    assert "## Release 1.1.0" in out.read_text(encoding="utf-8")
    w.close()
