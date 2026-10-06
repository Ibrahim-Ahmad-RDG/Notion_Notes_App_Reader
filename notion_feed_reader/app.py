"""Application entry point."""
from __future__ import annotations

import sys

# QtWebEngine must be imported before the QApplication is created.
from PyQt6 import QtWebEngineWidgets  # noqa: F401
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from notion_feed_reader import APP_NAME, __version__


def _use_system_certificates() -> None:
    """Trust the Windows certificate store, so HTTPS works behind corporate TLS inspection."""
    try:
        import truststore
        truststore.inject_into_ssl()
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    _use_system_certificates()
    app = QApplication(argv if argv is not None else sys.argv)
    app.setOrganizationName("NotionDWFeedReader")
    app.setApplicationName("NotionDWFeedReader")
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")

    from notion_feed_reader.ui.main_window import MainWindow

    window = MainWindow()
    window.show()
    QTimer.singleShot(0, window.start)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
