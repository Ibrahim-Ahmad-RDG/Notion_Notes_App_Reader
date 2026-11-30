"""User preferences shared by both editions (the Settings dialog edits these).

Values are stored under the same keys the app already used (theme,
interpret_markdown, export_options, ...), so existing settings carry over.
Each edition supplies get/put functions for its own store (QSettings or the
Tk JSON file); values read back as strings from QSettings are coerced here.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields, replace
from typing import Any, Callable, Optional

from notion_feed_reader import themes
from notion_feed_reader.export import FORMATS, ExportOptions

# Sign-in methods, in the order of the sign-in window's tabs.
LOGIN_METHODS: list[tuple[str, str]] = [
    ("browser", "Sign in with Notion (recommended)"),
    ("session_token", "Session token (token_v2)"),
    ("integration", "Integration token (official API)"),
]

# (minimum, maximum) for numeric settings
LIMITS = {
    "hover_delay_ms": (200, 3000),
    "preview_font_size": (8, 20),
    "recent_limit": (5, 50),
}


@dataclass
class Preferences:
    theme: str = themes.DEFAULT
    interpret_markdown: bool = True
    hover_preview: bool = True
    hover_delay_ms: int = 600
    preview_font_size: int = 10
    recent_limit: int = 15
    # Off: closing the app clears the feed on screen and the next start is empty (housekeeping).
    # A new key on purpose: older versions saved "reopen_last" = true for everyone.
    reopen_last_feed: bool = False
    export_options: ExportOptions = field(default_factory=ExportOptions)
    export_dir: str = ""
    # Account / sign-in
    remember_sign_in: bool = True           # keep the sign-in in Windows Credential Manager
    auto_sign_in: bool = True               # use the saved sign-in at start-up
    login_method: str = "browser"           # tab the sign-in window opens on (see LOGIN_METHODS)
    clear_browser_on_sign_out: bool = True  # sign out also clears the Notion login cookies
    avatar: str = "notion"                  # sidebar picture: see notion_feed_reader.avatar.SOURCES
    avatar_file: str = ""                   # your own picture (a copy in the app's data folder)
    # Offline library (see notion_feed_reader.offline)
    offline_enabled: bool = True            # keep a copy of everything loaded, for use without a connection
    offline_contents: bool = False          # also download every note's page content when a feed loads
    # Change log (see notion_feed_reader.changelog)
    changelog_enabled: bool = True          # write a log of what changed when workspaces are refreshed
    changelog_dir: str = ""                 # "" = changelog.default_log_dir()
    changelog_rows: bool = True             # also compare the notes inside databases
    changelog_contents: bool = True         # and each note's page content, logged in full when it changes
    changelog_feeds: bool = True            # log changes when a page or database is loaded or reloaded
    changelog_always: bool = False          # write a log even when nothing changed
    # Updates (see notion_feed_reader.updates)
    update_check: str = "daily"             # how often to look for a new version: updates.CHECKS
    update_action: str = "notify"           # what to do when there is one: updates.ACTIONS
    update_skipped: str = ""                # a version the user chose to skip
    update_last_check: str = ""             # when updates were last checked (ISO time, UTC)

    @property
    def changelog_folder(self):
        from pathlib import Path
        from notion_feed_reader.changelog import default_log_dir
        return Path(self.changelog_dir).expanduser() if self.changelog_dir.strip() else default_log_dir()

    def normalized(self) -> "Preferences":
        """A copy with every value valid: known theme, numbers within LIMITS."""
        values = {}
        for name, (lo, hi) in LIMITS.items():
            values[name] = min(hi, max(lo, int(getattr(self, name))))
        theme = self.theme if self.theme == themes.SYSTEM or self.theme in themes.THEMES else themes.DEFAULT
        fmt = self.export_options.fmt if self.export_options.fmt in FORMATS else "markdown"
        method = self.login_method if self.login_method in dict(LOGIN_METHODS) else "browser"
        from notion_feed_reader.avatar import SOURCES
        avatar = self.avatar if self.avatar in dict(SOURCES) else "notion"
        from notion_feed_reader.updates import ACTIONS, CHECKS
        check = self.update_check if self.update_check in dict(CHECKS) else "daily"
        action = self.update_action if self.update_action in dict(ACTIONS) else "notify"
        return replace(self, theme=theme, export_options=replace(self.export_options, fmt=fmt),
                       login_method=method, avatar=avatar, update_check=check, update_action=action, **values)

    # -------------------------------------------------------- persistence
    @classmethod
    def load(cls, get: Callable[[str], Any]) -> "Preferences":
        """Read from a store; ``get(key)`` returns None for missing keys."""
        defaults = cls()
        values: dict[str, Any] = {}
        for f in fields(cls):
            raw = get(f.name)
            if raw is None:
                continue
            default = getattr(defaults, f.name)
            if f.name == "export_options":
                values[f.name] = _export_options(raw) or default
            elif isinstance(default, bool):
                values[f.name] = _bool(raw, default)
            elif isinstance(default, int):
                values[f.name] = _int(raw, default)
            else:
                values[f.name] = str(raw)
        return cls(**values).normalized()

    def save(self, put: Callable[[str, Any], None]) -> None:
        """Write every setting with ``put(key, value)``; export options as a dict."""
        prefs = self.normalized()
        for f in fields(prefs):
            value = getattr(prefs, f.name)
            put(f.name, asdict(value) if f.name == "export_options" else value)


def _bool(raw: Any, default: bool) -> bool:
    if isinstance(raw, bool):
        return raw
    text = str(raw).strip().lower()
    if text in ("true", "1", "yes", "on"):
        return True
    if text in ("false", "0", "no", "off"):
        return False
    return default


def _int(raw: Any, default: int) -> int:
    try:
        return int(float(raw))
    except (TypeError, ValueError):
        return default


def _export_options(raw: Any) -> Optional[ExportOptions]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return None
    if not isinstance(raw, dict):
        return None
    known = {k: v for k, v in raw.items() if k in ExportOptions.__dataclass_fields__}
    try:
        return ExportOptions(**known)
    except TypeError:
        return None
