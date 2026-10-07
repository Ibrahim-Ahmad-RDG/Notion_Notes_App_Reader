import struct
import sys

import pytest

from notion_feed_reader.resources import ICON_ICO, ICON_PNG, icon_pngs


def test_app_name_and_unchanged_storage_name():
    # The visible name changed in 1.9.0; the storage name must not, or users are signed out and
    # lose their settings, Recent list and filters.
    from notion_feed_reader import APP_NAME, STORAGE_ID, auth, errors
    from notion_feed_reader.tk_ui import settings
    assert APP_NAME == "Notion Notes Reader"
    assert STORAGE_ID == "NotionDWFeedReader"
    assert auth.KEYRING_SERVICE == STORAGE_ID
    assert errors.log_dir().name == STORAGE_ID
    assert settings.app_data_dir().name == STORAGE_ID


def _png_size(path):
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


def test_high_res_png_icons():
    files = icon_pngs()
    sizes = [int(p.stem.split("-")[1]) for p in files]
    assert sizes == sorted(sizes, reverse=True) and {16, 32, 256, 512, 1024} <= set(sizes)
    for p, size in zip(files, sizes):
        assert _png_size(p) == (size, size)
    assert max(int(p.stem.split("-")[1]) for p in icon_pngs(256)) == 256


_ICON_PROBE = r'''
import ctypes, ctypes.wintypes as wt, sys, tkinter as tk
sys.path.insert(0, sys.argv[1])
from notion_feed_reader.tk_ui.app import _apply_icon
root = tk.Tk(); root.geometry("200x100+0+0"); _apply_icon(root)
for _ in range(3):
    root.update()
class ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", wt.BOOL), ("x", wt.DWORD), ("y", wt.DWORD),
                ("hbmMask", ctypes.c_void_p), ("hbmColor", ctypes.c_void_p)]
class BITMAP(ctypes.Structure):
    _fields_ = [("t", wt.LONG), ("w", wt.LONG), ("h", wt.LONG), ("wb", wt.LONG),
                ("p", wt.WORD), ("bpp", wt.WORD), ("bits", ctypes.c_void_p)]
user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
user32.SendMessageW.restype = ctypes.c_void_p
user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p]
icon = user32.SendMessageW(ctypes.c_void_p(user32.GetParent(root.winfo_id())), 0x7F, 1, None)  # ICON_BIG
info = ICONINFO(); user32.GetIconInfo(ctypes.c_void_p(icon), ctypes.byref(info))
bm = BITMAP(); gdi32.GetObjectW(ctypes.c_void_p(info.hbmColor), ctypes.sizeof(bm), ctypes.byref(bm))
print(f"{bm.w}x{bm.h}")
root.destroy()
'''


@pytest.mark.skipif(sys.platform != "win32", reason="Windows window icons")
def test_tk_window_gets_256px_icon():
    # Runs in its own process: Tcl cannot start a second interpreter in a process
    # once one has been destroyed, which would break the Tk smoke test.
    import subprocess
    from pathlib import Path
    root_dir = str(Path(__file__).resolve().parents[1])
    out = subprocess.run([sys.executable, "-c", _ICON_PROBE, root_dir], capture_output=True, text=True,
                         timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "256x256"


def test_icon_files_present_and_valid():
    assert ICON_PNG.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    data = ICON_ICO.read_bytes()
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    assert (reserved, kind) == (0, 1) and count >= 6
    sizes = []
    for i in range(count):
        w, h, _, _, _, _, length, offset = struct.unpack("<BBBBHHII", data[6 + 16 * i: 22 + 16 * i])
        sizes.append(w or 256)
        assert data[offset:offset + 8] == b"\x89PNG\r\n\x1a\n" and offset + length <= len(data)
    assert {16, 32, 48, 256} <= set(sizes)
