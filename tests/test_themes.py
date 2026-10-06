import pytest

from notion_feed_reader import themes
from notion_feed_reader.themes import THEMES, contrast, resolve

AA = 4.5


@pytest.mark.parametrize("theme", THEMES.values(), ids=lambda t: t.key)
def test_theme_meets_wcag_aa(theme):
    for bg_name in ("surface", "window", "alt_row", "input", "button"):
        bg = getattr(theme, bg_name)
        assert contrast(theme.text, bg) >= AA, f"text on {bg_name}"
        assert contrast(theme.muted, bg) >= AA, f"muted on {bg_name}"
    assert contrast(theme.link, theme.surface) >= AA, "links"
    assert contrast(theme.accent_text, theme.accent) >= AA, "selected rows"
    assert contrast(theme.text, theme.code_bg) >= AA and contrast(theme.text, theme.callout_bg) >= AA


def test_contrast_reference_values():
    assert round(contrast("#000000", "#ffffff"), 1) == 21.0
    assert contrast("#777777", "#777777") == 1.0


def test_colorref_is_bgr():
    assert themes.colorref("#112233") == 0x00332211
    assert themes.colorref("ffffff") == 0x00FFFFFF


@pytest.mark.parametrize("theme", THEMES.values(), ids=lambda t: t.key)
def test_title_bar_text_is_readable(theme):
    # The title bar uses the window colour as background and the text colour for its title.
    assert contrast(theme.text, theme.window) >= AA


_TITLE_BAR_PROBE = r'''
import sys, tkinter as tk
sys.path.insert(0, sys.argv[1])
from notion_feed_reader import themes
root = tk.Tk(); root.geometry("200x100+0+0"); root.update()
import ctypes
hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
print(all(themes.style_title_bar(hwnd, t) for t in themes.THEMES.values()))
root.destroy()
'''


@pytest.mark.skipif(not themes.supports_caption_colours(), reason="needs Windows 11")
def test_title_bar_colours_are_accepted_by_windows():
    # Own process: a second Tk interpreter in the test process would break the Tk smoke test.
    import subprocess
    import sys
    from pathlib import Path
    out = subprocess.run([sys.executable, "-c", _TITLE_BAR_PROBE, str(Path(__file__).resolve().parents[1])],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "True"


def test_resolve_system_and_unknown():
    assert resolve("dark") is themes.DARK
    assert resolve("system", system_dark=True) is themes.DARK
    assert resolve("system", system_dark=False) is themes.LIGHT
    assert resolve("no-such-theme", system_dark=False) is themes.LIGHT
    assert [k for k, _ in themes.CHOICES][0] == "system"
