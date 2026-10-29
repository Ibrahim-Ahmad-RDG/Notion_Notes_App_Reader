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
    assert resolve("system", system_dark=False) is themes.EVERNOTE  # the default look in light mode
    assert resolve("no-such-theme", system_dark=False) is themes.EVERNOTE
    assert [k for k, _ in themes.CHOICES][0] == "system"


@pytest.mark.parametrize("theme", THEMES.values(), ids=lambda t: t.key)
def test_sidebar_and_status_labels_are_readable(theme):
    assert contrast(theme.side_text, theme.side_bg) >= AA and contrast(theme.side_muted, theme.side_bg) >= AA
    assert contrast(theme.side_text, theme.side_active) >= AA, "open item in the sidebar"
    assert contrast(theme.text, theme.list_bg) >= AA and contrast(theme.muted, theme.list_bg) >= AA
    for status in ("Done", "In progress", "Planned", "Archived"):
        bg, fg = themes.status_colours(theme, status)
        assert contrast(fg, bg) >= AA, status


def test_status_kinds_are_recognised_by_their_words():
    kinds = {v: themes.status_kind(v) for v in ("Done", "Released", "In review", "In progress", "Not started",
                                                 "Backlog", "Planned", "Archived")}
    assert kinds == {"Done": "done", "Released": "done", "In review": "progress", "In progress": "progress",
                     "Not started": "planned", "Backlog": "planned", "Planned": "planned", "Archived": ""}
    assert themes.mix("#000000", "#ffffff", 0.5) == "#808080"


def test_every_sidebar_stands_apart_from_the_note_list():
    for theme in themes.THEMES.values():
        assert themes.contrast(theme.side_bg, theme.list_bg) >= 1.08, theme.name
        # Sidebar text stays readable on its own background (WCAG AA for normal text).
        assert themes.contrast(theme.side_text, theme.side_bg) >= 4.5, theme.name
        assert themes.contrast(theme.side_muted, theme.side_bg) >= 4.5, theme.name
