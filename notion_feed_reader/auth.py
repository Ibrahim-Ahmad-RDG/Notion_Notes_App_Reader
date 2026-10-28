"""Credentials and their storage in the OS credential vault.

Credentials are stored with ``keyring`` (Windows Credential Manager on
Windows), never in plain-text settings files.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Optional

from notion_feed_reader import STORAGE_ID
from notion_feed_reader.notion import AuthError

KEYRING_SERVICE = STORAGE_ID
KEYRING_KEY = "credentials"

MODE_SESSION = "session"          # token_v2 cookie from a normal Notion login
MODE_INTEGRATION = "integration"  # official API integration token


@dataclass
class Credentials:
    mode: str
    token: str
    user_id: str = ""
    host: str = ""  # Notion host the session cookie belongs to (session mode only)


def split_account(account: str) -> tuple[str, str]:
    """(name, email) from the signed-in account, "Alex Example <alex@example.com>"; email may be ""."""
    account = (account or "").strip()
    if account.endswith(">") and " <" in account:
        name, email = account[:-1].rsplit(" <", 1)
        return name.strip(), email.strip()
    return account, ""  # only a name, or only an email address (shown once)


def describe(creds: Optional[Credentials], name: str = "", saved: Optional[bool] = None) -> list[str]:
    """Plain-language account status lines for the Settings window."""
    if not creds:
        return ["Not signed in."]
    if creds.mode == MODE_INTEGRATION:
        method = "Integration token (official Notion API)"
    else:
        host = (creds.host or "https://app.notion.com").replace("https://", "")
        method = f"Notion session ({host})"
    lines = [f"Signed in as {name or 'a Notion user'}", f"Method: {method}"]
    if saved is not None:
        lines.append("Saved on this computer (Windows Credential Manager)" if saved
                     else "Not saved: you will need to sign in again next time")
    return lines


def make_source(creds: Credentials):
    if creds.mode == MODE_SESSION:
        from notion_feed_reader.notion.internal import InternalNotionClient
        return InternalNotionClient(creds.token, creds.user_id, creds.host)
    if creds.mode == MODE_INTEGRATION:
        from notion_feed_reader.notion.official import OfficialNotionClient
        return OfficialNotionClient(creds.token)
    raise AuthError(f"Unknown credential mode {creds.mode!r}")


def _keyring():
    try:
        import keyring
        return keyring
    except Exception:  # keyring missing or no backend available
        return None


def save(creds: Credentials) -> bool:
    kr = _keyring()
    if not kr:
        return False
    try:
        kr.set_password(KEYRING_SERVICE, KEYRING_KEY, json.dumps(asdict(creds)))
        return True
    except Exception:
        return False


def load() -> Optional[Credentials]:
    kr = _keyring()
    if not kr:
        return None
    try:
        raw = kr.get_password(KEYRING_SERVICE, KEYRING_KEY)
        if not raw:
            return None
        data = json.loads(raw)
        return Credentials(**{k: v for k, v in data.items() if k in Credentials.__dataclass_fields__})
    except Exception:
        return None


def clear() -> None:
    kr = _keyring()
    if not kr:
        return
    try:
        kr.delete_password(KEYRING_SERVICE, KEYRING_KEY)
    except Exception:
        pass
