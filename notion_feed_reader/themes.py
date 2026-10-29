"""Colour themes shared by both editions.

Each theme is a small set of semantic colours; the PyQt6 and Tkinter editions
map them onto their own widgets. Every theme is checked by the test suite
against WCAG AA contrast (4.5:1) for text, muted text, links and selection.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    key: str
    name: str
    dark: bool
    window: str       # window / panel background
    surface: str      # content areas: tables, preview, popups
    button: str       # buttons and toolbars
    input: str        # text fields
    text: str
    muted: str        # secondary text: property names, hints
    border: str
    accent: str       # selection, focus
    accent_text: str  # text on the accent colour
    link: str
    alt_row: str      # alternating table rows
    code_bg: str      # inline code and code blocks
    callout_bg: str
    # The workspace sidebar and the note list; empty = the window colours (most themes).
    sidebar: str = ""
    sidebar_text: str = ""
    sidebar_muted: str = ""
    sidebar_active: str = ""
    pane: str = ""        # the note list behind the cards

    @property
    def side_bg(self) -> str:
        return self.sidebar or self.window

    @property
    def side_text(self) -> str:
        return self.sidebar_text or self.text

    @property
    def side_muted(self) -> str:
        return self.sidebar_muted or self.muted

    @property
    def side_active(self) -> str:
        """The open item in the sidebar (the selected tree row)."""
        return self.sidebar_active or mix(self.accent, self.side_bg, 0.2)

    @property
    def side_input(self) -> str:
        """Text fields in the sidebar."""
        return mix(self.side_text, self.side_bg, 0.08) if self.sidebar else self.input

    @property
    def list_bg(self) -> str:
        return self.pane or self.window

    @property
    def hover(self) -> str:
        """Background of a hovered button or row."""
        return mix(self.text, self.surface, 0.07)

    @property
    def strong_border(self) -> str:
        """Outline of text fields and secondary buttons (a little darker than pane borders)."""
        return mix(self.text, self.border, 0.12)

    @property
    def accent_tint(self) -> str:
        """Pale accent: the active formatting button, menu highlight, selected-card outline."""
        return mix(self.accent, self.surface, 0.3 if self.dark else 0.12)

    @property
    def accent_hover(self) -> str:
        return mix("#ffffff" if self.dark else "#000000", self.accent, 0.12)


LIGHT = Theme("light", "Light", False,
              window="#f3f3f2", surface="#ffffff", button="#fbfbfb", input="#ffffff",
              text="#1f2328", muted="#5f6670", border="#d0d4d9",
              accent="#0b63c1", accent_text="#ffffff", link="#0b63c1",
              alt_row="#f6f7f8", code_bg="#f1f0ec", callout_bg="#f1f0ec",
              sidebar="#e6e8eb")  # a shade darker than the note list, so the two panes stand apart

DARK = Theme("dark", "Dark", True,
             window="#1e1f22", surface="#26282c", button="#2f3136", input="#2b2d31",
             text="#e6e6e6", muted="#a4abb6", border="#41444a",
             accent="#2f6fde", accent_text="#ffffff", link="#79b0ff",
             alt_row="#2c2e33", code_bg="#33363c", callout_bg="#30333a",
             sidebar="#141517")  # a shade darker than the note list, so the two panes stand apart

SEPIA = Theme("sepia", "Sepia", False,
              window="#ece2cf", surface="#f8f1e3", button="#f3e9d6", input="#fbf6ec",
              text="#3b2f22", muted="#6e5d47", border="#d3c3a6",
              accent="#9a4a24", accent_text="#ffffff", link="#8a3f17",
              alt_row="#f1e6d1", code_bg="#ebdfc8", callout_bg="#eee2ca",
              sidebar="#e4d7bf", sidebar_muted="#68573f")  # muted text darkened to stay readable on it

OCEAN = Theme("ocean", "Ocean", True,
              window="#0f1d2b", surface="#13263a", button="#1a3047", input="#112234",
              text="#e3eef7", muted="#9db4c9", border="#2a4760",
              accent="#15777b", accent_text="#ffffff", link="#f6a04d",
              alt_row="#182d44", code_bg="#1c3249", callout_bg="#1a3548",
              sidebar="#07111b")

HIGH_CONTRAST = Theme("high_contrast", "High contrast", True,
                      window="#000000", surface="#000000", button="#000000", input="#000000",
                      text="#ffffff", muted="#e0e0e0", border="#ffffff",
                      accent="#00e5ff", accent_text="#000000", link="#ffff00",
                      alt_row="#141414", code_bg="#1c1c1c", callout_bg="#1c1c1c",
                      sidebar="#141414")  # near-black, so the sidebar still shows against the black list

# Evernote-style: a dark workspace sidebar, a soft grey note list, white notes and a deep green
# (the brand green #00a82d is too light for white text, about 3:1). The default in light mode.
EVERNOTE = Theme("evernote", "Evernote style", False,
                 window="#f6f7f8", surface="#ffffff", button="#ffffff", input="#ffffff",
                 text="#1f2328", muted="#5b6470", border="#e3e6ea",
                 accent="#00782f", accent_text="#ffffff", link="#00782f",
                 alt_row="#f6f7f8", code_bg="#f6f7f8", callout_bg="#f1f8f3",
                 sidebar="#1e2227", sidebar_text="#e6e8eb", sidebar_muted="#a4acb6", sidebar_active="#2e3f35",
                 pane="#f6f7f8")

# Laid out like the Evernote style: a deep coloured sidebar beside a light note list and white notes.
BLUE = Theme("blue", "Blue", False,
             window="#f5f8fc", surface="#ffffff", button="#ffffff", input="#ffffff",
             text="#1b2433", muted="#56657a", border="#dfe6ef",
             accent="#1d5fd1", accent_text="#ffffff", link="#1a5ac7",
             alt_row="#f5f8fc", code_bg="#eef3f9", callout_bg="#edf3fd",
             sidebar="#14294a", sidebar_text="#e6eef9", sidebar_muted="#a3b4cc", sidebar_active="#24427a",
             pane="#f2f6fb")

PURPLE = Theme("purple", "Purple", False,
               window="#f7f5fb", surface="#ffffff", button="#ffffff", input="#ffffff",
               text="#221d2e", muted="#635a74", border="#e4dfee",
               accent="#6b3fc4", accent_text="#ffffff", link="#6b3fc4",
               alt_row="#f7f5fb", code_bg="#f3effa", callout_bg="#f3eefc",
               sidebar="#2a1f42", sidebar_text="#ece6f7", sidebar_muted="#b3a8c9", sidebar_active="#44336b",
               pane="#f4f1fa")

THEMES: dict[str, Theme] = {t.key: t for t in (LIGHT, DARK, SEPIA, OCEAN, BLUE, PURPLE, HIGH_CONTRAST, EVERNOTE)}

SYSTEM = "system"
DEFAULT = SYSTEM
CHOICES: list[tuple[str, str]] = [(SYSTEM, "System (follow Windows)")] + [(t.key, t.name) for t in THEMES.values()]


def windows_prefers_dark() -> bool:
    """Whether Windows is set to dark mode for apps."""
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return value == 0
    except OSError:
        return False


def resolve(key: str, system_dark: bool | None = None) -> Theme:
    """The Theme for a setting value; "system" follows Windows (the Evernote style in light mode)."""
    if key in THEMES:
        return THEMES[key]
    dark = windows_prefers_dark() if system_dark is None else system_dark
    return DARK if dark else EVERNOTE


# ------------------------------------------------------------------ status labels
_STATUS_WORDS = (
    ("done", ("done", "complete", "released", "shipped", "published", "live", "closed", "resolved", "approved")),
    ("progress", ("progress", "doing", "review", "testing", "active", "started", "draft", "wip", "blocked")),
    ("planned", ("planned", "todo", "to do", "to-do", "not started", "backlog", "next", "idea", "new", "open")),
)
# (light background, light text, dark background, dark text) for each kind
_STATUS_COLOURS = {
    "done": ("#e1f2e7", "#17663a", "#1d3a29", "#9fe0b6"),
    "progress": ("#fff1cc", "#6e4a00", "#3b3115", "#f2cf75"),
    "planned": ("#e5edfb", "#234e9c", "#1c2c48", "#a9c4f5"),
}


def status_kind(value: str) -> str:
    """'done', 'progress', 'planned' or '' for a status or select value (by its words)."""
    v = value.lower()
    if "not started" in v:
        return "planned"
    for kind, words in _STATUS_WORDS:
        if any(w in v for w in words):
            return kind
    return ""


def status_colours(theme: "Theme", value: str) -> tuple[str, str]:
    """(background, text) of the coloured label a status value is shown in."""
    kind = status_kind(value)
    if kind and theme.key != "high_contrast":
        lb, lt, db, dt = _STATUS_COLOURS[kind]
        return (db, dt) if theme.dark else (lb, lt)
    return mix(theme.text, theme.surface, 0.08), theme.text


def mix(a: str, b: str, t: float) -> str:
    """Colour ``a`` laid over ``b`` at strength ``t`` (0..1), as #rrggbb."""
    ca, cb = a.lstrip("#"), b.lstrip("#")
    out = [round(int(ca[i:i + 2], 16) * t + int(cb[i:i + 2], 16) * (1 - t)) for i in (0, 2, 4)]
    return "#%02x%02x%02x" % tuple(out)


DWMWA_BORDER_COLOR, DWMWA_CAPTION_COLOR, DWMWA_TEXT_COLOR = 34, 35, 36
WINDOWS_11_BUILD = 22000


def colorref(colour: str) -> int:
    """'#RRGGBB' -> Windows COLORREF (0x00BBGGRR)."""
    c = colour.lstrip("#")
    r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    return (b << 16) | (g << 8) | r


def supports_caption_colours() -> bool:
    """Custom title bar colours need Windows 11."""
    return sys.platform == "win32" and sys.getwindowsversion().build >= WINDOWS_11_BUILD


def style_title_bar(hwnd: int, theme: "Theme") -> bool:
    """Make a window's title bar blend with the theme.

    Windows 11: title bar background = the theme's window colour (so it runs
    into the toolbar), title text = text colour, border = border colour.
    Windows 10 only supports a light or dark title bar, which is set either way.
    Returns True when the theme's colours were applied.
    """
    if sys.platform != "win32" or not hwnd:
        return False
    applied = False
    try:
        import ctypes
        dwm = ctypes.windll.dwmapi

        def set_attr(attribute: int, value) -> bool:
            return dwm.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), attribute, ctypes.byref(value),
                                             ctypes.sizeof(value)) == 0

        dark = ctypes.c_int(1 if theme.dark else 0)  # also picks matching caption button glyphs
        for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (new id, then pre-20H1 id)
            if set_attr(attribute, dark):
                break
        if supports_caption_colours():
            applied = all([
                set_attr(DWMWA_CAPTION_COLOR, ctypes.c_uint(colorref(theme.window))),
                set_attr(DWMWA_TEXT_COLOR, ctypes.c_uint(colorref(theme.text))),
                set_attr(DWMWA_BORDER_COLOR, ctypes.c_uint(colorref(theme.border))),
            ])
        # Repaint the frame now rather than on the next activation.
        swp_nosize, swp_nomove, swp_nozorder, swp_framechanged = 0x1, 0x2, 0x4, 0x20
        ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(hwnd), None, 0, 0, 0, 0,
                                          swp_nosize | swp_nomove | swp_nozorder | swp_framechanged)
    except Exception:
        return False
    return applied


def set_native_menus_dark(dark: bool) -> bool:
    """Make this process's native Windows menus (drop-down menus) dark or light.

    Uses uxtheme's SetPreferredAppMode / FlushMenuThemes (exported by ordinal
    only, Windows 10 1903+). Widely used by desktop apps, but undocumented, so
    any failure just leaves the menus as they are.
    """
    if sys.platform != "win32" or sys.getwindowsversion().build < 18362:
        return False
    try:
        import ctypes
        uxtheme = ctypes.WinDLL("uxtheme")
        set_preferred_app_mode, flush_menu_themes = uxtheme[135], uxtheme[136]
        force_dark, force_light = 2, 3
        set_preferred_app_mode(force_dark if dark else force_light)
        flush_menu_themes()
        return True
    except Exception:
        return False


# ------------------------------------------------------------------ contrast
def _luminance(colour: str) -> float:
    c = colour.lstrip("#")
    channels = [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio between two #rrggbb colours (1..21)."""
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)
