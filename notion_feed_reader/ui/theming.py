"""Apply themes to the PyQt6 edition."""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QEvent, QObject, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QPalette
from PyQt6.QtWidgets import QApplication, QMenu, QWidget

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


_current: Theme = themes.EVERNOTE


def current_theme() -> Theme:
    """The theme the app is shown in (for widgets that paint themselves)."""
    return _current


def _indicator_image(t: Theme) -> str:
    """A check mark in the accent text colour, as a PNG file for the check-box style (QSS needs a file)."""
    import tempfile
    from pathlib import Path
    from notion_feed_reader.ui import icons
    folder = Path(tempfile.gettempdir()) / "NotionNotesReader"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"check-{t.accent_text.lstrip('#')}.png"
    if not path.exists():
        icons.pixmap("check", t.accent_text, 16).toImage().save(str(path))
    return path.as_posix()


def sidebar_palette(t: Theme) -> QPalette:
    """The workspace sidebar's own colours (dark in the Evernote style), so tree arrows stay visible."""
    p = palette(t)
    for role, colour in {QPalette.ColorRole.Window: t.side_bg, QPalette.ColorRole.Base: t.side_bg,
                         QPalette.ColorRole.AlternateBase: t.side_bg, QPalette.ColorRole.Text: t.side_text,
                         QPalette.ColorRole.WindowText: t.side_text, QPalette.ColorRole.ButtonText: t.side_text,
                         QPalette.ColorRole.PlaceholderText: t.side_muted, QPalette.ColorRole.Button: t.side_bg,
                         QPalette.ColorRole.Highlight: t.side_active,
                         QPalette.ColorRole.HighlightedText: t.side_text}.items():
        p.setColor(role, QColor(colour))
    return p


def stylesheet(t: Theme) -> str:
    """The app-wide look: rounded controls, flat tool buttons, slim scroll bars, the sidebar and panes.

    Widgets opt in to special looks by object name (#sidebar, #notePane, #readerBar) or by the
    "primary" / "nav" / "section" properties.
    """
    check = _indicator_image(t)
    return f"""
QToolTip {{ color: {t.text}; background-color: {t.surface}; border: 1px solid {t.border}; padding: 4px; }}
QMainWindow, QDialog {{ background: {t.window}; }}
QMainWindow::separator {{ background: {t.border}; width: 1px; height: 1px; }}
QPushButton {{ background: {t.button}; color: {t.text}; border: 1px solid {t.strong_border}; border-radius: 8px;
    padding: 5px 14px; min-height: 20px; }}
QPushButton:hover {{ background: {t.hover}; }}
QPushButton:pressed {{ background: {t.accent_tint}; }}
QPushButton:disabled {{ color: {t.muted}; background: {t.alt_row}; border-color: {t.border}; }}
QPushButton:focus {{ border-color: {t.accent}; }}
QPushButton[primary="true"] {{ background: {t.accent}; color: {t.accent_text}; border: 1px solid {t.accent};
    font-weight: 600; }}
QPushButton[primary="true"]:hover {{ background: {t.accent_hover}; border-color: {t.accent_hover}; }}
QPushButton[primary="true"]:disabled {{ background: {t.alt_row}; color: {t.muted}; border-color: {t.border}; }}
QToolButton {{ background: transparent; color: {t.text}; border: 1px solid transparent; border-radius: 6px;
    padding: 4px 8px; }}
QToolButton:hover {{ background: {t.hover}; }}
QToolButton:checked {{ background: {t.accent_tint}; color: {t.text}; border-color: {t.accent_tint}; }}
QLineEdit {{ background: {t.input}; color: {t.text}; border: 1px solid {t.strong_border}; border-radius: 8px;
    padding: 5px 8px; selection-background-color: {t.accent}; selection-color: {t.accent_text}; }}
QLineEdit:focus {{ border-color: {t.accent}; }}
QLineEdit[flat="true"] {{ border: 0; border-bottom: 2px solid {t.border}; border-radius: 0; padding: 4px 0;
    background: transparent; }}
QLineEdit[flat="true"]:focus {{ border-bottom-color: {t.accent}; }}
QMenuBar {{ background: {t.window}; color: {t.text}; border-bottom: 1px solid {t.border}; padding: 2px 4px; }}
QMenuBar::item {{ padding: 4px 10px; border-radius: 6px; background: transparent; }}
QMenuBar::item:selected {{ background: {t.hover}; }}
QMenu {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.strong_border}; border-radius: 10px;
    padding: 6px; }}
QMenu::item {{ padding: 7px 28px 7px 10px; border-radius: 6px; margin: 0 2px; }}
QMenu::item:selected {{ background: {t.accent_tint}; color: {t.text}; }}
QMenu::item:disabled {{ color: {t.muted}; }}
QMenu::icon {{ padding-left: 10px; }}
QMenu::separator {{ height: 1px; background: {t.border}; margin: 5px 10px; }}
QMenu::right-arrow {{ width: 8px; height: 8px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t.strong_border}; border-radius: 3px; min-height: 28px; }}
QScrollBar::handle:horizontal {{ background: {t.strong_border}; border-radius: 3px; min-width: 28px; }}
QScrollBar::handle:hover {{ background: {t.muted}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QSplitter::handle {{ background: {t.border}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 1px; }}
QHeaderView::section {{ background: {t.window}; color: {t.muted}; border: 0; border-bottom: 1px solid {t.border};
    border-right: 1px solid {t.border}; padding: 6px 8px; font-weight: 600; }}
QTableView {{ gridline-color: {t.border}; border: 0; background: {t.surface}; }}
QTabWidget::pane {{ border: 1px solid {t.border}; border-radius: 8px; background: {t.surface}; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {t.muted}; padding: 6px 14px; border: 0;
    border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {t.text}; border-bottom-color: {t.accent}; }}
QTabBar::tab:hover {{ color: {t.text}; }}
QStatusBar {{ background: {t.window}; color: {t.muted}; border-top: 1px solid {t.border}; }}
QStatusBar QLabel {{ color: {t.muted}; padding: 0 6px; }}
QTextBrowser, QTextEdit {{ border: 0; background: {t.surface}; }}
QDockWidget {{ border: 0; }}

#sidebar {{ background: {t.side_bg}; }}
#sidebar QLabel {{ color: {t.side_text}; background: transparent; }}
#sidebar QLabel[section="true"] {{ color: {t.side_muted}; font-size: 8pt; font-weight: 600; padding: 6px 8px 2px; }}
#sidebar QLabel[muted="true"] {{ color: {t.side_muted}; }}
#sidebar QLabel#avatar {{ background: {t.accent}; color: {t.accent_text}; border-radius: 16px; font-weight: 600; }}
#sidebar QLabel#avatar[photo="true"] {{ background: transparent; }}
QFrame#updateBanner {{ background: {themes.mix(t.accent, t.window, 0.12)};
    border-bottom: 1px solid {themes.mix(t.accent, t.window, 0.35)}; }}
QLabel#updateBannerText {{ color: {t.text}; font-weight: 600; }}
#sidebar QTreeWidget {{ background: transparent; color: {t.side_text}; border: 0; outline: 0; }}
#sidebar QTreeWidget::item {{ padding: 4px 2px; border-radius: 6px; }}
#sidebar QTreeWidget::item:hover {{ background: {t.side_input}; }}
#sidebar QTreeWidget::item:selected {{ background: {t.side_active}; color: {t.side_text}; }}
#sidebar QLineEdit {{ background: {t.side_input}; color: {t.side_text}; border: 1px solid {t.side_input};
    selection-background-color: {t.accent}; }}
#sidebar QLineEdit:focus {{ border-color: {t.accent}; }}
#sidebar QPushButton {{ background: {t.side_input}; color: {t.side_text}; border: 1px solid {t.side_input}; }}
#sidebar QPushButton:hover {{ background: {t.side_active}; }}
#sidebar QPushButton#newNote {{ background: {t.accent}; color: {t.accent_text}; border: 0; border-radius: 18px;
    min-height: 26px; font-weight: 600; font-size: 10.5pt; }}
#sidebar QPushButton#newNote:hover {{ background: {t.accent_hover}; }}
#sidebar QPushButton#newNote:disabled {{ background: {t.side_input}; color: {t.side_muted}; }}
#sidebar QPushButton[nav="true"] {{ background: transparent; border: 0; text-align: left; padding: 6px 10px;
    color: {t.side_text}; }}
#sidebar QPushButton[nav="true"]:hover {{ background: {t.side_input}; }}
#sidebar QSplitter::handle {{ background: transparent; }}
#sidebar QToolButton[section="true"] {{ padding: 2px; margin-right: 4px; border-radius: 5px; }}
#sidebar QToolButton[section="true"]:hover {{ background: {t.side_input}; }}
#notePane {{ background: {t.list_bg}; }}
#notePane QLabel {{ background: transparent; }}
#notePane QListView {{ background: {t.list_bg}; border: 0; outline: 0; }}
#notePane QLabel#countLabel {{ color: {t.muted}; }}
#viewSwitch {{ background: {t.hover}; border-radius: 8px; }}
#viewSwitch QToolButton {{ padding: 3px 12px; color: {t.muted}; }}
#viewSwitch QToolButton:checked {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border}; }}
#readerBar {{ background: {t.surface}; border-bottom: 1px solid {t.border}; }}
#readerBar QLabel {{ color: {t.muted}; }}
#noteReader, #noteEditor {{ background: {t.surface}; }}
#editorFooter {{ background: {t.window}; border-top: 1px solid {t.border}; }}
#editorToolbar {{ border-bottom: 1px solid {t.border}; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {t.strong_border}; border-radius: 4px;
    background: {t.input}; }}
QCheckBox::indicator:hover {{ border-color: {t.accent}; }}
QCheckBox::indicator:checked {{ background: {t.accent}; border-color: {t.accent}; image: url({check}); }}
QCheckBox::indicator:disabled {{ background: {t.alt_row}; border-color: {t.border}; }}
QCheckBox::indicator:checked:disabled {{ background: {t.strong_border}; border-color: {t.strong_border}; }}

#settingsSide {{ background: {t.window}; border-right: 1px solid {t.border}; }}
QLabel#settingsHeading {{ font-size: 14pt; font-weight: 700; padding: 0 8px 12px; }}
#settingsNav {{ background: transparent; border: 0; outline: 0; }}
#settingsNav::item {{ color: {t.muted}; padding: 0 8px; border-radius: 8px; margin: 1px 0; }}
#settingsNav::item:hover {{ background: {t.hover}; color: {t.text}; }}
#settingsNav::item:selected {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border}; }}
#settingsPage {{ background: {t.surface}; }}
QLabel#settingsTitle {{ font-size: 15pt; font-weight: 700; }}
QLabel#settingsSubtitle, QLabel#settingsHint {{ color: {t.muted}; }}
QGroupBox#settingsCard {{ background: {t.surface}; border: 1px solid {t.border}; border-radius: 10px;
    margin-top: 26px; padding: 12px 14px 10px; }}
QGroupBox#settingsCard::title {{ subcontrol-origin: margin; subcontrol-position: top left; left: 2px;
    padding: 0 0 6px 0; color: {t.muted}; }}
#settingsFooter {{ background: {t.window}; border-top: 1px solid {t.border}; }}
QPushButton#linkButton {{ background: transparent; border: 0; color: {t.link}; padding: 6px 2px; }}
QPushButton#linkButton:hover {{ color: {t.accent_hover}; text-decoration: underline; }}
"""


def preview_css(t: Theme, base_pt: int = 10) -> str:
    """Default stylesheet for the preview and hover QTextBrowsers (headings scale with the text size)."""
    h1, h2, h3, h4 = round(base_pt * 2.2), round(base_pt * 1.9), round(base_pt * 1.4), round(base_pt * 1.15)
    return f"""
body {{ font-size: {base_pt}pt; color: {t.text}; line-height: 150%; }}
h1 {{ font-size: {h1}pt; font-weight: 700; margin-top: 6px; }}
h2 {{ font-size: {h2}pt; font-weight: 700; margin-top: 6px; margin-bottom: 10px; }}
h3 {{ font-size: {h3}pt; font-weight: 600; margin-top: 16px; }}
h4, h5, h6 {{ font-size: {h4}pt; font-weight: 600; margin-top: 12px; }}
p, li {{ line-height: 160%; }}
a {{ color: {t.link}; text-decoration: none; }}
table.props {{ margin-bottom: 14px; border-top: 1px solid {t.border}; border-bottom: 1px solid {t.border}; }}
table.props th {{ text-align: left; padding: 5px 24px 5px 0; color: {t.muted}; font-weight: normal; border: 0;
    background: transparent; }}
table.props td {{ padding: 5px 0; border: 0; }}
pre {{ background: {t.code_bg}; padding: 12px; font-family: "Cascadia Mono", Consolas, monospace; }}
code {{ background: {t.code_bg}; font-family: "Cascadia Mono", Consolas, monospace; }}
blockquote {{ border-left: 3px solid {t.accent}; padding-left: 10px; color: {t.muted}; }}
table {{ border-collapse: collapse; }} td, th {{ border: 1px solid {t.border}; padding: 6px; }}
th {{ background: {t.alt_row}; }}
"""


def ui_font(point_size: float = 10.0) -> QFont:
    """Windows 11's Segoe UI Variable where installed, else Segoe UI."""
    font = QFont()
    font.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Arial"])
    font.setPointSizeF(point_size if point_size > 0 else 10.0)
    return font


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
        global _current
        _current = self.theme
        self.app.setStyle("Fusion")  # Fusion honours the palette fully
        self.app.setFont(ui_font(self.app.font().pointSizeF()))
        self.app.setPalette(palette(self.theme))
        self.app.setStyleSheet(stylesheet(self.theme))
        for w in self.app.topLevelWidgets():
            if w.isWindow() and w.isVisible():
                themes.style_title_bar(int(w.winId()), self.theme)
        self.changed.emit(self.theme)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        kind = event.type()
        if isinstance(obj, QMenu):
            if kind == QEvent.Type.Polish:  # rounded corners need a frameless, see-through window
                obj.setWindowFlags(obj.windowFlags() | Qt.WindowType.FramelessWindowHint
                                   | Qt.WindowType.NoDropShadowWindowHint)
                obj.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            elif kind == QEvent.Type.Show:
                self._menu_icons(obj)
            return False
        # New windows and dialogs get a matching title bar when first shown.
        if kind == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            themes.style_title_bar(int(obj.winId()), self.theme)
        return False

    def _menu_icons(self, menu: QMenu) -> None:
        """Line icons beside menu commands (by name), in the theme's colours."""
        from notion_feed_reader import icon_shapes
        from notion_feed_reader.ui import icons
        t = self.theme
        for action in menu.actions():
            if action.isSeparator() or action.isCheckable():
                continue
            name = action.property("auto_icon") or ("" if not action.icon().isNull()
                                                    else icon_shapes.menu_icon(action.text()))
            if name:
                action.setProperty("auto_icon", name)
                action.setIcon(icons.icon(name, t.muted, disabled=t.strong_border))
