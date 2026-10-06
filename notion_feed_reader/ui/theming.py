"""Apply themes to the PyQt6 edition."""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QEvent, QObject, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QGuiApplication, QPalette
from PyQt6.QtWidgets import QApplication, QWidget

from notion_feed_reader import themes
from notion_feed_reader.themes import Theme


def palette(t: Theme) -> QPalette:
    p = QPalette()
    roles = {
        QPalette.ColorRole.Window: t.window,
        QPalette.ColorRole.WindowText: t.text,
        QPalette.ColorRole.Base: t.surface,
        QPalette.ColorRole.AlternateBase: t.alt_row,
        QPalette.ColorRole.ToolTipBase: t.surface,
        QPalette.ColorRole.ToolTipText: t.text,
        QPalette.ColorRole.PlaceholderText: t.muted,
        QPalette.ColorRole.Text: t.text,
        QPalette.ColorRole.Button: t.button,
        QPalette.ColorRole.ButtonText: t.text,
        QPalette.ColorRole.BrightText: t.link,
        QPalette.ColorRole.Highlight: t.accent,
        QPalette.ColorRole.HighlightedText: t.accent_text,
        QPalette.ColorRole.Link: t.link,
        QPalette.ColorRole.LinkVisited: t.link,
        QPalette.ColorRole.Mid: t.border,
        QPalette.ColorRole.Midlight: t.alt_row,
        QPalette.ColorRole.Dark: t.border,
        QPalette.ColorRole.Shadow: "#000000",
        QPalette.ColorRole.Light: t.button,
    }
    for role, colour in roles.items():
        p.setColor(role, QColor(colour))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, role, QColor(t.muted))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Highlight, QColor(t.border))
    return p


def stylesheet(t: Theme) -> str:
    return (f"QToolTip {{ color: {t.text}; background-color: {t.surface}; border: 1px solid {t.border}; }}\n"
            f"QTableView {{ gridline-color: {t.border}; }}\n")


def preview_css(t: Theme, base_pt: int = 10) -> str:
    """Default stylesheet for the preview and hover QTextBrowsers (headings scale with the text size)."""
    h1, h2, h3 = round(base_pt * 2), round(base_pt * 1.6), round(base_pt * 1.3)
    return f"""
body {{ font-size: {base_pt}pt; }}
h1 {{ font-size: {h1}pt; }} h2 {{ font-size: {h2}pt; }} h3 {{ font-size: {h3}pt; }}
a {{ color: {t.link}; }}
table.props th {{ text-align: left; padding-right: 12px; color: {t.muted}; font-weight: normal; }}
pre {{ background: {t.code_bg}; padding: 8px; }}
code {{ background: {t.code_bg}; }}
blockquote {{ border-left: 3px solid {t.border}; padding-left: 8px; color: {t.muted}; }}
table {{ border-collapse: collapse; }} td, th {{ border: 1px solid {t.border}; padding: 4px; }}
"""


def _system_is_dark() -> bool:
    app = QGuiApplication.instance()
    try:
        return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except AttributeError:  # Qt < 6.5
        return themes.windows_prefers_dark()


class ThemeManager(QObject):
    """Owns the current theme, applies it application-wide and to every window's title bar."""

    changed = pyqtSignal(object)  # Theme

    def __init__(self, key: str = themes.DEFAULT, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.app = QApplication.instance()
        self.key = key if key == themes.SYSTEM or key in themes.THEMES else themes.DEFAULT
        self.theme = themes.resolve(self.key, _system_is_dark())
        self.app.installEventFilter(self)
        try:
            self.app.styleHints().colorSchemeChanged.connect(self._on_system_scheme)
        except AttributeError:
            pass
        self._apply()

    def set_key(self, key: str) -> None:
        self.key = key
        self.theme = themes.resolve(key, _system_is_dark())
        self._apply()

    def _on_system_scheme(self, *_args) -> None:
        if self.key == themes.SYSTEM:
            self.set_key(themes.SYSTEM)

    def _apply(self) -> None:
        self.app.setStyle("Fusion")  # Fusion honours the palette fully
        self.app.setPalette(palette(self.theme))
        self.app.setStyleSheet(stylesheet(self.theme))
        for w in self.app.topLevelWidgets():
            if w.isWindow() and w.isVisible():
                themes.set_dark_title_bar(int(w.winId()), self.theme.dark)
        self.changed.emit(self.theme)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        # New windows and dialogs get a matching title bar when first shown.
        if event.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            themes.set_dark_title_bar(int(obj.winId()), self.theme.dark)
        return False
