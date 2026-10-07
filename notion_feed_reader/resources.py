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
PNG_DIR = ASSETS / "png"


def icon_pngs(max_size: int = 1024) -> list[Path]:
    """High-resolution PNG renderings of the icon, largest first."""
    files = [(int(p.stem.split("-")[1]), p) for p in PNG_DIR.glob("app-*.png")]
    return [p for size, p in sorted(files, reverse=True) if size <= max_size]


def set_hires_window_icon(hwnd: int, ico: Path = ICON_ICO) -> None:
    """Give a window the full-resolution icon on Windows.

    Windows uses a window's "big" icon for Alt+Tab, Task View and the taskbar,
    scaling it as needed; Tk only provides 32 px there, so those views look
    soft. Load the 256 px entry for "big" and the exact system size for "small".
    """
    if sys.platform != "win32" or not hwnd or not ico.exists():
        return
    try:
        import ctypes
        user32 = ctypes.windll.user32
        user32.LoadImageW.restype = ctypes.c_void_p
        user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p]
        image_icon, lr_loadfromfile = 1, 0x10
        wm_seticon, icon_small, icon_big = 0x80, 0, 1
        small_w, small_h = user32.GetSystemMetrics(49), user32.GetSystemMetrics(50)  # SM_CXSMICON/SM_CYSMICON
        big = user32.LoadImageW(None, str(ico), image_icon, 256, 256, lr_loadfromfile)
        small = user32.LoadImageW(None, str(ico), image_icon, small_w, small_h, lr_loadfromfile)
        if big:
            user32.SendMessageW(ctypes.c_void_p(hwnd), wm_seticon, icon_big, ctypes.c_void_p(big))
        if small:
            user32.SendMessageW(ctypes.c_void_p(hwnd), wm_seticon, icon_small, ctypes.c_void_p(small))
    except Exception:
        pass

# Lets Windows group the windows under our own taskbar icon instead of python.exe's.
APP_USER_MODEL_ID = "NotionDWFeedReader.ReleaseNotesReader"  # unchanged: keeps taskbar pins working


def set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:
        pass
