"""Application entry point."""
from __future__ import annotations

import sys

# QtWebEngine must be imported before the QApplication is created.
from PyQt6 import QtWebEngineWidgets  # noqa: F401
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from notion_feed_reader import STORAGE_ID, __version__
from notion_feed_reader.errors import log_exception
from notion_feed_reader.resources import ICON_ICO, set_windows_app_id


def _use_system_certificates() -> None:
    """Trust the Windows certificate store, so HTTPS works behind corporate TLS inspection."""
    try:
        import truststore
        truststore.inject_into_ssl()
    except Exception:
        pass


def _install_error_handler() -> None:
    """Log unexpected errors and show them, instead of losing them in a windowed .exe."""
    def hook(exc_type, exc, tb) -> None:
        path = log_exception(exc_type, exc, tb)
        if sys.stderr:
            sys.__excepthook__(exc_type, exc, tb)
        if QApplication.instance():
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.critical(None, "Unexpected error", f"{exc_type.__name__}: {exc}\n\nDetails were saved to:\n{path}")

    sys.excepthook = hook


def main(argv: list[str] | None = None) -> int:
    _install_error_handler()
    _use_system_certificates()
    set_windows_app_id()
    app = QApplication(argv if argv is not None else sys.argv)
    app.setWindowIcon(QIcon(str(ICON_ICO)))
    app.setOrganizationName(STORAGE_ID)
    app.setApplicationName(STORAGE_ID)
    # No setApplicationDisplayName: Qt would append it to every window title ("… - Notion Notes Reader").
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")  # the window's ThemeManager applies the chosen theme's palette

    from notion_feed_reader.ui.main_window import MainWindow

    window = MainWindow()
    window.show()
    QTimer.singleShot(0, window.start)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
