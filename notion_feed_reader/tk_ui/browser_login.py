"""Notion sign-in window for the Tkinter edition, run as a separate process.

Tkinter has no embedded browser, so this helper opens the real Notion login
page in a pywebview window (Edge WebView2 on Windows). It waits until Notion
sets the ``token_v2`` session cookie, closes itself and writes one JSON object
to ``--out FILE`` (or stdout when no file is given):

    {"token": "...", "user_id": "...", "host": "https://app.notion.com"}

or ``{}`` if the window was closed before signing in. It runs in its own
process because pywebview needs the main thread for its own GUI loop.

Usage: python -m notion_feed_reader.tk_ui.browser_login [--storage DIR] [--url URL] [--out FILE]
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time

LOGIN_URL = "https://app.notion.com/login"


def find_session(cookies) -> dict:
    """Pick the Notion session out of pywebview's list of SimpleCookie objects."""
    found: dict = {}
    for jar in cookies or []:
        for name, morsel in jar.items():
            domain = morsel.get("domain") or ""
            if "notion.com" not in domain and "notion.so" not in domain:
                continue
            if name == "token_v2" and morsel.value:
                found["token"] = morsel.value
                found["host"] = "https://app.notion.com" if "notion.com" in domain else "https://www.notion.so"
            elif name == "notion_user_id" and morsel.value:
                found["user_id"] = morsel.value
    return found if found.get("token") else {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--storage", default="", help="profile folder, so the login is remembered")
    parser.add_argument("--url", default=LOGIN_URL)
    parser.add_argument("--out", default="", help="file to write the JSON result to")
    args = parser.parse_args(argv)

    import webview

    result: dict = {}
    closed = threading.Event()

    def watch(window) -> None:
        window.events.closed += closed.set
        while not closed.is_set():
            time.sleep(1)
            try:
                session = find_session(window.get_cookies())
            except Exception:
                continue
            if session:
                result.update(session)
                window.destroy()
                return

    window = webview.create_window("Sign in to Notion", args.url, width=980, height=760)
    if args.storage:
        webview.start(watch, window, private_mode=False, storage_path=args.storage)
    else:
        webview.start(watch, window)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(result, fh)
    elif sys.stdout:
        sys.stdout.write(json.dumps(result) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
