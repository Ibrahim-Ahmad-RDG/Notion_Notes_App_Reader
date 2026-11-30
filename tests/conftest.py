import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def private_folders(tmp_path_factory, monkeypatch):
    """Keep tests out of the real app data and Documents folders (change-log snapshots, logs, error log,
    offline library)."""
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("APPDATA", str(home / "AppData"))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    return home


@pytest.fixture(autouse=True)
def no_update_checks(monkeypatch):
    """Tests never contact GitHub: the update check and download fail unless a test fakes them."""
    from notion_feed_reader import updates

    def offline(*_a, **_k):
        raise updates.UpdateError("Tests do not check for updates.")
    monkeypatch.setattr(updates, "fetch_latest", offline)
    monkeypatch.setattr(updates, "download", offline)
    monkeypatch.setattr(updates, "launch", offline)


@pytest.fixture(autouse=True)
def no_blocking_message_boxes(monkeypatch):
    """A message box nobody answers would hang the run. Boxes are recorded instead (raising inside a Qt
    slot would abort the process) and the test fails afterwards with their text. Tests that expect a box
    patch it themselves."""
    try:
        from PyQt6.QtWidgets import QMessageBox
    except ImportError:
        yield
        return
    shown: list[str] = []

    def record(kind):
        def box(_parent, title, text, *args, **kwargs):
            shown.append(f"{kind}: {title}: {text}")
            return QMessageBox.StandardButton.Ok
        return box

    for kind in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, kind, staticmethod(record(kind)))

    def exec_box(self):
        shown.append(f"box: {self.windowTitle()}: {self.text()}")
        return 0
    monkeypatch.setattr(QMessageBox, "exec", exec_box)
    yield
    assert not shown, f"Unexpected message box(es): {shown}"


def new_tk_root():
    """A fresh Tk root for a test. Python 3.14's Tcl sometimes fails to start when a process creates and
    destroys many roots, as the test suite does (the app makes one): "Can't find a usable init.tcl",
    "tk wasn't installed properly", "invalid command name tcl_findLibrary". Start-up is retried."""
    import time
    import tkinter as tk
    for attempt in range(5):
        try:
            return tk.Tk()
        except tk.TclError as exc:
            if attempt == 4:
                raise
            time.sleep(0.2)
