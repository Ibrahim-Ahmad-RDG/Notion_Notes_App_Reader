"""Updates (PyQt6 edition): the notification bar, the "new version" window and the checks behind them.

What happens when a new version is found follows Settings → Updates (see notion_feed_reader.updates):
tell you, download it and ask, or download it and install it when you close the app.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Callable, Optional

from PyQt6.QtCore import QObject, Qt, QTimer, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QProgressDialog, QPushButton, QTextBrowser, QToolButton,
    QVBoxLayout, QWidget,
)

from notion_feed_reader import __version__, updates
from notion_feed_reader.ui.workers import Task, TaskRunner

EDITION = "qt"


class UpdateBanner(QFrame):
    """A slim bar along the top of the window: "Version 2.9.0 is available", What's new, Install, ×."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("updateBanner")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.text = QLabel()
        self.text.setObjectName("updateBannerText")
        self.whats_new = QPushButton("What's new")
        self.whats_new.setObjectName("linkButton")
        self.whats_new.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action = QPushButton("Install")
        self.action.setProperty("primary", True)
        self.close_btn = QToolButton()
        self.close_btn.setText("✕")
        self.close_btn.setToolTip("Hide until the next check")
        self.close_btn.setAutoRaise(True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 6, 8, 6)
        layout.addWidget(self.text, 1)
        layout.addWidget(self.whats_new)
        layout.addWidget(self.action)
        layout.addWidget(self.close_btn)
        self.close_btn.clicked.connect(self.hide)
        self.hide()


class UpdateDialog(QDialog):
    """A new version: its release notes, and Install / Skip this version / Later."""

    INSTALL, SKIP, LATER = 1, 2, 0

    def __init__(self, release: updates.Release, parent=None, *, can_install: bool, ready: bool = False) -> None:
        super().__init__(parent)
        self.setWindowTitle("Update available")
        self.resize(560, 480)
        self.choice = self.LATER
        title = QLabel(f"<b>Notion Notes Reader {release.version}</b> is available. You have {__version__}.")
        title.setWordWrap(True)
        when = QLabel(f"Released {release.published}." if release.published else "")
        when.setProperty("muted", True)
        notes = QTextBrowser()
        notes.setOpenExternalLinks(True)
        notes.setMarkdown(updates.notes_text(release))
        hint = QLabel("The app closes, updates itself and opens again. Your settings, sign-in and saved notes are "
                      "kept." if can_install else
                      "This copy runs from the source code, so it cannot update itself: get the new version from "
                      "the release page.")
        hint.setWordWrap(True)
        hint.setProperty("muted", True)
        skip = QPushButton("Skip this version")
        skip.clicked.connect(lambda: self._done(self.SKIP))
        later = QPushButton("Later")
        later.clicked.connect(lambda: self._done(self.LATER))
        install = QPushButton(("Install now" if ready else "Download and install") if can_install
                              else "Open the release page")
        install.setProperty("primary", True)
        install.setDefault(True)
        install.clicked.connect(lambda: self._done(self.INSTALL))
        buttons = QHBoxLayout()
        buttons.addWidget(skip)
        buttons.addStretch(1)
        buttons.addWidget(later)
        buttons.addWidget(install)
        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(when)
        layout.addWidget(notes, 1)
        layout.addWidget(hint)
        layout.addLayout(buttons)

    def _done(self, choice: int) -> None:
        self.choice = choice
        self.accept()


class UpdateController(QObject):
    """Checks for, downloads and installs updates for the main window.

    ``get_prefs``/``save_prefs`` read and store the Preferences (for the last check and a skipped version);
    ``quit_app`` closes the window, which asks about unsaved changes first."""

    def __init__(self, window: QWidget, banner: UpdateBanner, *, get_prefs: Callable, save_prefs: Callable,
                 quit_app: Callable[[], None], runner: Optional[TaskRunner] = None) -> None:
        super().__init__(window)
        self.window, self.banner = window, banner
        self.get_prefs, self.save_prefs, self.quit_app = get_prefs, save_prefs, quit_app
        self.runner = runner or TaskRunner(self)
        self.release: Optional[updates.Release] = None
        self.downloaded: Optional[Path] = None
        self.install_on_close = False   # Settings: "install when I close the app"
        self.checking = False
        self.downloading = False
        banner.whats_new.clicked.connect(lambda: self.show_release())
        banner.action.clicked.connect(self._banner_action)

    # ---------------------------------------------------------------- checks
    def auto_check(self) -> None:
        """At start-up: check if Settings → Updates says one is due."""
        p = self.get_prefs()
        if updates.last_install_failed():
            QMessageBox.warning(self.window, "Update", "The last update could not be installed, so this version "
                                "was kept. Try again from Help → Check for updates.")
        if updates.due(p.update_check, p.update_last_check):
            self.check(manual=False)

    def check(self, manual: bool = True) -> None:
        """Help → Check for updates (manual) or the automatic check."""
        if self.checking:
            return
        self.checking = True
        skipped = self.get_prefs().update_skipped
        if manual:
            self._status("Checking for updates…")

        def ok(result: updates.CheckResult) -> None:
            self.checking = False
            self._record(update_last_check=updates.now_iso())
            self._status("")
            self.release = result.release if result.newer else None
            if not result.newer:
                if manual:
                    QMessageBox.information(self.window, "Check for updates",
                                            f"You have the latest version ({__version__}).")
                return
            if result.skipped and not manual:
                return  # the user chose to skip this version: stay quiet until a newer one
            self._found(manual)

        def fail(exc: Exception) -> None:
            self.checking = False
            self._status("")
            if manual:
                QMessageBox.warning(self.window, "Check for updates", str(exc))

        self.runner.start(Task(updates.check, skipped, lock=None), ok, fail)

    def _found(self, manual: bool) -> None:
        action = self.get_prefs().update_action
        if manual:
            self._show_banner()
            self.show_release()
        elif action in ("download", "install") and updates.can_install():
            self._download(then=lambda: self._ready(action))
        else:
            self._show_banner()

    def _ready(self, action: str) -> None:
        """A downloaded update: ask now ("download") or install when the app closes ("install")."""
        if action == "install":
            self.install_on_close = True
            self._show_banner()
        else:
            self._show_banner()
            self.show_release()

    # ---------------------------------------------------------------- banner
    def _show_banner(self) -> None:
        r = self.release
        if not r:
            return
        if self.install_on_close and self.downloaded:
            text = f"Version {r.version} is downloaded and installs when you close the app."
            action = "Restart now"
        elif self.downloaded:
            text, action = f"Version {r.version} is ready to install.", "Install"
        else:
            text = f"Version {r.version} is available (you have {__version__})."
            action = "Install" if updates.can_install() else "Download"
        self.banner.text.setText(text)
        self.banner.action.setText(action)
        self.banner.show()

    def _banner_action(self) -> None:
        if updates.can_install():
            self.install_now()
        else:
            self.show_release()

    # ---------------------------------------------------------------- the window
    def show_release(self) -> None:
        r = self.release
        if not r:
            return
        dialog = UpdateDialog(r, self.window, can_install=updates.can_install(), ready=bool(self.downloaded))
        dialog.exec()
        choice = dialog.choice
        dialog.deleteLater()
        if choice == UpdateDialog.SKIP:
            self._record(update_skipped=r.version)
            self.install_on_close = False
            self.banner.hide()
        elif choice == UpdateDialog.INSTALL:
            if updates.can_install():
                self.install_now()
            else:
                QDesktopServices.openUrl(QUrl(r.url))

    # ---------------------------------------------------------------- download and install
    def _download(self, then: Callable[[], None], dialog: Optional[QProgressDialog] = None) -> None:
        r = self.release
        asset = updates.asset_for(r, EDITION) if r else None
        if not asset:
            if dialog:
                dialog.close()
                QMessageBox.warning(self.window, "Update", "This release has no download for this edition yet. "
                                    "Get it from the release page instead.")
                QDesktopServices.openUrl(QUrl(r.url if r else updates.RELEASES_PAGE))
            return
        if self.downloading:
            return
        self.downloading = True

        def run(progress, cancelled):
            return updates.download(asset, progress=lambda d, t: progress(d, t, ""), cancelled=cancelled)

        def on_progress(done: int, total: int, _text: str) -> None:
            if dialog:
                dialog.setMaximum(max(1, total // 1024))
                dialog.setValue(done // 1024)
            elif total:
                self._status(f"Downloading version {r.version}… {done * 100 // total}%")

        def ok(path) -> None:
            self.downloading = False
            self.downloaded = Path(path)
            self._status("")
            if dialog:
                dialog.close()
            then()

        def fail(exc: Exception) -> None:
            self.downloading = False
            self._status("")
            if dialog:
                dialog.close()
                QMessageBox.warning(self.window, "Update", str(exc))

        task = self.runner.start(Task(run, report_progress=True, lock=None), ok, fail, on_progress)
        if dialog:
            dialog.canceled.connect(task.cancel)

    def install_now(self) -> None:
        """Download (with a progress window) if needed, then close the app so the update installs."""
        if not self.release:
            return
        if not self.downloaded:
            progress = QProgressDialog(f"Downloading version {self.release.version}…", "Cancel", 0, 100, self.window)
            progress.setWindowTitle("Update")
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(0)
            progress.setValue(0)
            self._download(then=self.install_now, dialog=progress)
            return
        try:
            self.script = updates.prepare_install(self.downloaded, EDITION, restart=True)
        except (updates.UpdateError, OSError) as exc:
            QMessageBox.warning(self.window, "Update", str(exc))
            return
        self.restart_after = True
        self.install_on_close = True
        QTimer.singleShot(0, self.quit_app)

    def on_close(self) -> None:
        """The window is closing: start the installer if an update is waiting for it."""
        if not (self.install_on_close and self.downloaded and updates.can_install()):
            return
        try:
            script = getattr(self, "script", None) or updates.prepare_install(
                self.downloaded, EDITION, restart=getattr(self, "restart_after", False))
            updates.launch(script)
        except (updates.UpdateError, OSError):
            pass  # keep closing; the update is offered again next time

    # ---------------------------------------------------------------- helpers
    def _record(self, **changes) -> None:
        self.save_prefs(replace(self.get_prefs(), **changes))

    def _status(self, text: str) -> None:
        bar = getattr(self.window, "statusBar", None)
        if callable(bar):
            bar().showMessage(text, 0 if text else 1)
