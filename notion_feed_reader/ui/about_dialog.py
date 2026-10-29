"""Help > About (PyQt6 edition): the app icon and version, what it does, and details to copy."""
from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtCore import QT_VERSION_STR, Qt
from PyQt6.QtGui import QGuiApplication, QPixmap
from PyQt6.QtWidgets import QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from notion_feed_reader import APP_NAME, about
from notion_feed_reader.resources import PNG_DIR
from notion_feed_reader.ui import icons
from notion_feed_reader.ui.theming import current_theme

EDITION = "PyQt6 edition"


class AboutDialog(QDialog):
    def __init__(self, parent: Optional[QWidget], account: str, settings_path: str,
                 open_guide: Optional[Callable[[], None]] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        self.setFixedWidth(460)
        t = current_theme()
        self.setObjectName("about")
        self.setStyleSheet(f"""
#about {{ background: {t.surface}; }}
#about QLabel {{ background: transparent; color: {t.text}; }}
#aboutHero {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t.accent_tint}, stop:1 {t.surface}); }}
#about QLabel[muted="true"] {{ color: {t.muted}; }}
#about QLabel#aboutName {{ font-size: 15pt; font-weight: 700; }}
#about QLabel#aboutPill {{ background: {t.surface}; color: {t.accent}; border: 1px solid {t.border};
    border-radius: 10px; padding: 1px 10px; font-weight: 600; font-size: 9pt; }}
#about QLabel#aboutChip {{ background: {t.accent_tint}; border-radius: 8px; }}
#about QLabel#featureTitle {{ font-weight: 600; }}
#aboutCard {{ background: {t.window}; border: 1px solid {t.border}; border-radius: 10px; }}
#about QLabel#aboutLink {{ color: {t.link}; font-weight: 500; }}
""")
        self.rows = about.details(account, settings_path, f"Qt {QT_VERSION_STR}")

        hero = QWidget()
        hero.setObjectName("aboutHero")
        hero.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(28, 26, 28, 14)
        hl.setSpacing(8)
        logo = QLabel()
        ratio = QGuiApplication.instance().devicePixelRatio() if QGuiApplication.instance() else 1.0
        pix = QPixmap(str(PNG_DIR / ("app-256.png" if ratio > 1.25 else "app-128.png")))
        pix = pix.scaled(round(72 * ratio), round(72 * ratio), Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
        pix.setDevicePixelRatio(ratio)
        logo.setPixmap(pix)
        name = QLabel(APP_NAME)
        name.setObjectName("aboutName")
        self.version_label = QLabel(about.version_line(EDITION))
        self.version_label.setObjectName("aboutPill")
        lead = QLabel(about.DESCRIPTION)
        lead.setProperty("muted", True)
        lead.setWordWrap(True)
        lead.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for w in (logo, name, self.version_label):
            hl.addWidget(w, 0, Qt.AlignmentFlag.AlignHCenter)
        hl.addSpacing(4)
        hl.addWidget(lead)

        features = QVBoxLayout()
        features.setContentsMargins(28, 4, 28, 0)
        features.setSpacing(4)
        for icon, title, text in about.FEATURES:
            chip = QLabel()
            chip.setObjectName("aboutChip")
            chip.setFixedSize(32, 32)
            chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            chip.setPixmap(icons.pixmap(icon, t.accent, 16))
            head = QLabel(title)
            head.setObjectName("featureTitle")
            line = QLabel(text)
            line.setProperty("muted", True)
            words = QVBoxLayout()
            words.setSpacing(0)
            words.addWidget(head)
            words.addWidget(line)
            row = QHBoxLayout()
            row.setSpacing(12)
            row.addWidget(chip)
            row.addLayout(words, 1)
            features.addLayout(row)

        card = QFrame()
        card.setObjectName("aboutCard")
        grid = QGridLayout(card)
        grid.setContentsMargins(14, 10, 14, 10)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(4)
        for i, (key, value) in enumerate(self.rows):
            k = QLabel(key)
            k.setProperty("muted", True)
            # A long path has no spaces: let it wrap after each backslash (zero-width space).
            v = QLabel(value.replace("\\", "\\\u200b") if key == "Settings" else value)
            v.setWordWrap(True)
            v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            if key == "Settings":
                v.setStyleSheet("font-family: 'Cascadia Mono', Consolas, monospace; font-size: 8.5pt;")
            grid.addWidget(k, i, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(v, i, 1)
        grid.setColumnStretch(1, 1)

        guide = QLabel('<a href="#guide" style="text-decoration: none">Getting started guide</a>')
        guide.setObjectName("aboutLink")
        guide.setStyleSheet(f"a {{ color: {t.link}; }}")
        guide.linkActivated.connect(lambda _l: self._open_guide(open_guide))
        guide.setVisible(open_guide is not None)
        self.copy_btn = QPushButton("Copy details")
        self.copy_btn.setToolTip("Copy the version and these details, for example for a bug report")
        self.copy_btn.clicked.connect(self.copy_details)
        ok = QPushButton("OK")
        ok.setProperty("primary", True)
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        foot = QHBoxLayout()
        foot.setContentsMargins(28, 18, 28, 20)
        foot.addWidget(guide)
        foot.addStretch(1)
        foot.addWidget(self.copy_btn)
        foot.addWidget(ok)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(hero)
        layout.addLayout(features)
        layout.addSpacing(12)
        wrap = QHBoxLayout()
        wrap.setContentsMargins(28, 0, 28, 0)
        wrap.addWidget(card)
        layout.addLayout(wrap)
        layout.addLayout(foot)

    def details_text(self) -> str:
        return about.details_text(EDITION, self.rows)

    def copy_details(self) -> None:
        QGuiApplication.clipboard().setText(self.details_text())
        self.copy_btn.setText("Copied ✓")

    def _open_guide(self, open_guide: Optional[Callable[[], None]]) -> None:
        self.accept()
        if open_guide:
            open_guide()
