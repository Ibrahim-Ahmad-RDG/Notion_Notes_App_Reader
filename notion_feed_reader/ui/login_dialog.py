"""Sign-in dialog.

Three ways in:

1. *Sign in with Notion* - an embedded browser shows the real notion.so login
   page. Once you are signed in, Notion sets the ``token_v2`` session cookie,
   which the app picks up. This gives the app exactly the access your account
   has, including guest access to Altodata's workspace.
2. *Session token* - paste ``token_v2`` copied from your normal browser, for
   when the embedded login cannot be used (e.g. Google SSO blocks embedded
   browsers).
3. *Integration token* - the official API, if the workspace owner provides one.
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QStandardPaths, Qt, QUrl
from PyQt6.QtNetwork import QNetworkCookie
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QTabWidget, QVBoxLayout, QWidget,
)

from notion_feed_reader import STORAGE_ID
from notion_feed_reader.auth import MODE_INTEGRATION, MODE_SESSION, Credentials, make_source
from notion_feed_reader.notion.ids import extract_id
from notion_feed_reader.notion.internal import USER_AGENT
from notion_feed_reader.ui.workers import TaskRunner

LOGIN_URL = "https://app.notion.com/login"
NOTION_DOMAINS = ("notion.com", "notion.so")

_profile: Optional[QWebEngineProfile] = None


def shared_profile() -> QWebEngineProfile:
    """Persistent browser profile, so the Notion login survives restarts."""
    global _profile
    if _profile is None:
        _profile = QWebEngineProfile(STORAGE_ID, QApplication.instance())
        _profile.setHttpUserAgent(USER_AGENT)
        _profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
        data_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
        if data_dir:
            _profile.setPersistentStoragePath(data_dir + "/webengine")
    return _profile


def clear_browser_session() -> None:
    shared_profile().cookieStore().deleteAllCookies()


class _Page(QWebEnginePage):
    """Opens pop-ups (used by some SSO providers) in a separate window."""

    def __init__(self, profile: QWebEngineProfile, parent=None) -> None:
        super().__init__(profile, parent)
        self._popups: list[QDialog] = []

    def createWindow(self, _type):  # noqa: N802 (Qt override)
        dialog = QDialog(self.view().window() if self.view() else None)
        dialog.setWindowTitle("Sign in")
        dialog.resize(520, 680)
        view = QWebEngineView(dialog)
        page = _Page(self.profile(), view)
        view.setPage(page)
        page.windowCloseRequested.connect(dialog.close)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(view)
        dialog.finished.connect(lambda _=0, d=dialog: self._popups.remove(d) if d in self._popups else None)
        self._popups.append(dialog)
        dialog.show()
        return page


def _cookie_text(value) -> str:
    return bytes(value).decode("utf-8", "replace")


def _is_notion(cookie: QNetworkCookie) -> bool:
    return any(d in cookie.domain() for d in NOTION_DOMAINS)


def _host_for(cookie: QNetworkCookie) -> str:
    return "https://app.notion.com" if "notion.com" in cookie.domain() else "https://www.notion.so"


class LoginDialog(QDialog):
    METHOD_TABS = {"browser": 0, "session_token": 1, "integration": 2}

    def __init__(self, parent=None, default_method: str = "browser", remember_default: bool = True,
                 open_guide=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Sign in to Notion")
        self.resize(980, 760)
        self.credentials: Optional[Credentials] = None
        self.display_name = ""
        self.source_url = ""  # set when the user picks "Use this page"
        self.runner = TaskRunner(self)
        self._session_token = ""
        self._session_user = ""
        self._session_host = ""

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_browser_tab(), "Sign in with Notion")
        self.tabs.addTab(self._build_token_tab(), "Session token")
        self.tabs.addTab(self._build_integration_tab(), "Integration token")
        self.tabs.setCurrentIndex(self.METHOD_TABS.get(default_method, 0))

        self.remember = QCheckBox("Keep me signed in on this computer (stored in Windows Credential Manager)")
        self.remember.setChecked(remember_default)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.continue_btn = self.buttons.addButton("Continue", QDialogButtonBox.ButtonRole.AcceptRole)
        self.continue_btn.setDefault(True)
        self.buttons.accepted.connect(self._on_continue)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.remember)
        if open_guide:
            bottom = QHBoxLayout()
            guide = QLabel('<a href="#guide">📖 Step-by-step guide</a>')
            guide.linkActivated.connect(lambda _href: open_guide(self))
            bottom.addWidget(guide)
            bottom.addStretch(1)
            bottom.addWidget(self.buttons)
            layout.addLayout(bottom)
        else:
            layout.addWidget(self.buttons)

        store = shared_profile().cookieStore()
        store.cookieAdded.connect(self._on_cookie_added)
        store.cookieRemoved.connect(self._on_cookie_removed)
        store.loadAllCookies()

    # ----------------------------------------------------------- browser tab
    def _build_browser_tab(self) -> QWidget:
        w = QWidget()
        self.browser_status = QLabel("Sign in below with the account Altodata invited to the "
                                     "Digital Warrants pages. You will land in Notion once signed in.")
        self.browser_status.setWordWrap(True)
        self.view = QWebEngineView()
        self.view.setPage(_Page(shared_profile(), self.view))
        self.view.setUrl(QUrl(LOGIN_URL))
        self.view.urlChanged.connect(self._on_url_changed)

        back = QPushButton("◀ Back")
        back.clicked.connect(self.view.back)
        reload_btn = QPushButton("Reload")
        reload_btn.clicked.connect(self.view.reload)
        self.address = QLineEdit()
        self.address.setReadOnly(True)
        self.use_page_btn = QPushButton("Use this page as the release-notes source")
        self.use_page_btn.setToolTip("Browse to the release notes page or database, then click to load it.")
        self.use_page_btn.setEnabled(False)
        self.use_page_btn.clicked.connect(self._use_current_page)

        nav = QHBoxLayout()
        nav.addWidget(back)
        nav.addWidget(reload_btn)
        nav.addWidget(self.address, 1)
        nav.addWidget(self.use_page_btn)

        note = QLabel("<small>If “Continue with Google/Microsoft” is blocked here, sign in with your "
                      "email and the login code Notion sends you, or use the <b>Session token</b> tab.</small>")
        note.setWordWrap(True)

        layout = QVBoxLayout(w)
        layout.addWidget(self.browser_status)
        layout.addLayout(nav)
        layout.addWidget(self.view, 1)
        layout.addWidget(note)
        return w

    def _on_url_changed(self, url: QUrl) -> None:
        self.address.setText(url.toString())
        self.use_page_btn.setEnabled(bool(self._session_token) and extract_id(url.toString()) is not None)

    def _use_current_page(self) -> None:
        self.source_url = self.view.url().toString()
        self.tabs.setCurrentIndex(0)
        self._on_continue()

    def _on_cookie_added(self, cookie: QNetworkCookie) -> None:
        if not _is_notion(cookie):
            return
        name = _cookie_text(cookie.name())
        if name == "token_v2":
            token = _cookie_text(cookie.value())
            if token and token != self._session_token:
                self._session_token = token
                self._session_host = _host_for(cookie)
                self._verify_browser_session()
        elif name == "notion_user_id":
            self._session_user = _cookie_text(cookie.value())

    def _on_cookie_removed(self, cookie: QNetworkCookie) -> None:
        if _is_notion(cookie) and _cookie_text(cookie.name()) == "token_v2":
            self._session_token = ""
            self.browser_status.setText("Signed out of Notion. Sign in below.")
            self.use_page_btn.setEnabled(False)

    def _verify_browser_session(self) -> None:
        self.browser_status.setText("Notion session found — checking it…")
        creds = Credentials(MODE_SESSION, self._session_token, self._session_user, self._session_host)

        def ok(name: str) -> None:
            self.display_name = name
            self.browser_status.setText(
                f"✔ Signed in as <b>{name}</b>. Click <b>Continue</b>, or browse to the release notes "
                "page and click <b>Use this page as the release-notes source</b>."
            )
            self._on_url_changed(self.view.url())

        def fail(exc: Exception) -> None:
            self.browser_status.setText(f"Session cookie found but Notion did not accept it yet ({exc}). "
                                        "Finish signing in below.")

        self.runner.run(lambda: make_source(creds).whoami(), on_done=ok, on_failed=fail, lock=None)

    # ------------------------------------------------------------- token tabs
    def _build_token_tab(self) -> QWidget:
        w = QWidget()
        help_text = QLabel(
            "Use this if signing in through the embedded browser is not possible.<ol>"
            "<li>Sign in to <a href='https://app.notion.com'>Notion</a> in Chrome or Edge.</li>"
            "<li>Press <b>F12</b> → <b>Application</b> → <b>Cookies</b> → <b>https://app.notion.com</b> (or <b>www.notion.so</b>).</li>"
            "<li>Copy the value of <b>token_v2</b> (and optionally <b>notion_user_id</b>) below.</li></ol>"
            "<p>Treat this token like a password: it gives full access to your Notion account.</p>"
        )
        help_text.setOpenExternalLinks(True)
        help_text.setWordWrap(True)
        self.token_edit = QLineEdit()
        self.token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.token_edit.setPlaceholderText("token_v2 value")
        self.user_edit = QLineEdit()
        self.user_edit.setPlaceholderText("optional — needed only if you are signed in to several accounts")
        form = QFormLayout()
        form.addRow("token_v2", self.token_edit)
        form.addRow("notion_user_id", self.user_edit)
        layout = QVBoxLayout(w)
        layout.addWidget(help_text)
        layout.addLayout(form)
        layout.addStretch(1)
        return w

    def _build_integration_tab(self) -> QWidget:
        w = QWidget()
        help_text = QLabel(
            "Uses the official Notion API. This needs an <b>internal integration token</b> "
            "(starting <code>ntn_</code> or <code>secret_</code>) created by a workspace owner, and the release "
            "notes page must be shared with that integration (••• → Connections).<br><br>"
            "Guests cannot create integrations in someone else’s workspace, so to use this you would "
            "need to ask Altodata for a token. Otherwise use <b>Sign in with Notion</b>."
        )
        help_text.setWordWrap(True)
        self.integration_edit = QLineEdit()
        self.integration_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.integration_edit.setPlaceholderText("ntn_… or secret_…")
        form = QFormLayout()
        form.addRow("Integration token", self.integration_edit)
        layout = QVBoxLayout(w)
        layout.addWidget(help_text)
        layout.addLayout(form)
        layout.addStretch(1)
        return w

    # --------------------------------------------------------------- continue
    def _credentials_from_tab(self) -> Optional[Credentials]:
        index = self.tabs.currentIndex()
        if index == 0:
            if not self._session_token:
                QMessageBox.information(self, "Not signed in", "Finish signing in to Notion in the browser first.")
                return None
            return Credentials(MODE_SESSION, self._session_token, self._session_user, self._session_host)
        if index == 1:
            token = self.token_edit.text().strip()
            if not token:
                QMessageBox.information(self, "Token required", "Paste your token_v2 value.")
                return None
            return Credentials(MODE_SESSION, token, self.user_edit.text().strip())
        token = self.integration_edit.text().strip()
        if not token:
            QMessageBox.information(self, "Token required", "Paste the integration token.")
            return None
        return Credentials(MODE_INTEGRATION, token)

    def _on_continue(self) -> None:
        creds = self._credentials_from_tab()
        if not creds:
            return
        self.continue_btn.setEnabled(False)
        self.continue_btn.setText("Checking…")

        def ok(name: str) -> None:
            self.credentials = creds
            self.display_name = name
            self.accept()

        def fail(exc: Exception) -> None:
            self.continue_btn.setEnabled(True)
            self.continue_btn.setText("Continue")
            QMessageBox.warning(self, "Sign-in failed", f"Notion did not accept these credentials.\n\n{exc}")

        self.runner.run(lambda: make_source(creds).whoami(), on_done=ok, on_failed=fail, lock=None)

    @property
    def remember_me(self) -> bool:
        return self.remember.isChecked()

    def done(self, result: int) -> None:  # noqa: D401 (Qt override)
        store = shared_profile().cookieStore()
        for signal, slot in ((store.cookieAdded, self._on_cookie_added),
                             (store.cookieRemoved, self._on_cookie_removed)):
            try:
                signal.disconnect(slot)
            except TypeError:
                pass
        super().done(result)
