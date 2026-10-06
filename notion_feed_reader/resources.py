"""Bundled assets (icon) and Windows shell integration.

Paths are relative to this package, which also works inside a PyInstaller
build as long as ``notion_feed_reader/assets`` is bundled at the same path.
"""
from __future__ import annotations

import sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parent / "assets"
ICON_ICO = ASSETS / "app.ico"
ICON_PNG = ASSETS / "app.png"

# Lets Windows group the windows under our own taskbar icon instead of python.exe's.
APP_USER_MODEL_ID = "NotionDWFeedReader.ReleaseNotesReader"


def set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:
        pass
