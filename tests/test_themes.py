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


def test_resolve_system_and_unknown():
    assert resolve("dark") is themes.DARK
    assert resolve("system", system_dark=True) is themes.DARK
    assert resolve("system", system_dark=False) is themes.LIGHT
    assert resolve("no-such-theme", system_dark=False) is themes.LIGHT
    assert [k for k, _ in themes.CHOICES][0] == "system"
