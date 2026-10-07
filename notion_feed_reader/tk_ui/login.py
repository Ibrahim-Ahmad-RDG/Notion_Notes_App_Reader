"""Sign-in dialog for the Tkinter edition.

Three ways in, matching the PyQt6 edition:

1. *Sign in with Notion* - opens the real Notion login in a separate window
   (``browser_login`` helper, Edge WebView2) and picks up the ``token_v2``
   session cookie. This is what gives access to workspaces you are a guest in.
2. *Session token* - paste ``token_v2`` from your normal browser.
3. *Integration token* - the official API, if the workspace owner provides one.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Optional

from notion_feed_reader.auth import MODE_INTEGRATION, MODE_SESSION, Credentials, make_source
from notion_feed_reader.tk_ui.settings import app_data_dir
from notion_feed_reader.tk_ui.tasks import TaskRunner


def browser_storage_dir() -> str:
    return str(app_data_dir() / "webview")


def browser_login_available() -> bool:
    return importlib.util.find_spec("webview") is not None


def clear_browser_session() -> None:
    shutil.rmtree(browser_storage_dir(), ignore_errors=True)


def helper_command(out_file: str) -> list[str]:
    """Command line that starts the sign-in window process.

    From source it is ``python -m ...browser_login``; in a PyInstaller build
    ``sys.executable`` is the app itself, which handles ``--browser-login``.
    """
    args = ["--storage", browser_storage_dir(), "--out", out_file]
    if getattr(sys, "frozen", False):
        return [sys.executable, "--browser-login", *args]
    return [sys.executable, "-m", "notion_feed_reader.tk_ui.browser_login", *args]


class LoginDialog(tk.Toplevel):
    METHOD_TABS = {"browser": 0, "session_token": 1, "integration": 2}

    def __init__(self, master: tk.Misc, runner: TaskRunner, default_method: str = "browser",
                 remember_default: bool = True, open_guide=None) -> None:
        super().__init__(master)
        self._open_guide_window = open_guide  # (master) -> GuideWindow
        self.title("Sign in to Notion")
        self.transient(master)
        self.resizable(True, False)
        self.runner = runner
        self.credentials: Optional[Credentials] = None
        self.display_name = ""
        self._helper: Optional[subprocess.Popen] = None

        outer = ttk.Frame(self, padding=12)
        outer.pack(fill="both", expand=True)

        self.notebook = ttk.Notebook(outer)
        self.notebook.pack(fill="both", expand=True)
        self.notebook.add(self._browser_tab(), text="Sign in with Notion")
        self.notebook.add(self._token_tab(), text="Session token")
        self.notebook.add(self._integration_tab(), text="Integration token")
        self.notebook.select(self.METHOD_TABS.get(default_method, 0))

        self.remember = tk.BooleanVar(value=remember_default)
        ttk.Checkbutton(outer, text="Keep me signed in on this computer (stored in Windows Credential Manager)",
                        variable=self.remember).pack(anchor="w", pady=(10, 0))

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(10, 0))
        if open_guide:
            guide = ttk.Label(buttons, text="📖 Step-by-step guide", style="Link.TLabel", cursor="hand2")
            guide.pack(side="left")
            guide.bind("<Button-1>", lambda _e: self.open_guide())
        ttk.Button(buttons, text="Cancel", command=self._cancel).pack(side="right")
        self.continue_btn = ttk.Button(buttons, text="Continue", command=self._on_continue)
        self.continue_btn.pack(side="right", padx=(0, 6))

        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda _e: self._cancel())
        self.update_idletasks()
        self.minsize(640, self.winfo_reqheight())
        self._center()
        self.grab_set()

    def _center(self) -> None:
        m = self.master
        x = m.winfo_rootx() + max(0, (m.winfo_width() - self.winfo_reqwidth()) // 2)
        y = m.winfo_rooty() + max(0, (m.winfo_height() - self.winfo_reqheight()) // 3)
        self.geometry(f"+{x}+{y}")

    # ----------------------------------------------------------------- tabs
    def _browser_tab(self) -> ttk.Frame:
        f = ttk.Frame(self.notebook, padding=12)
        ttk.Label(f, wraplength=580, justify="left", text=(
            "Opens the Notion sign-in page in its own window. Sign in with the Notion account that can see "
            "the pages you want to read; the window closes by itself once you are signed in."
        )).pack(anchor="w")
        self.browser_btn = ttk.Button(f, text="Open Notion sign-in window…", command=self._start_browser_login)
        self.browser_btn.pack(anchor="w", pady=12)
        self.browser_status = ttk.Label(f, wraplength=580, justify="left", style="Muted.TLabel")
        self.browser_status.pack(anchor="w")
        if not browser_login_available():
            self.browser_btn.state(["disabled"])
            self.browser_status.configure(text=(
                "The sign-in window needs the 'pywebview' package (pip install pywebview). "
                "Use the Session token tab instead."))
        return f

    def _token_tab(self) -> ttk.Frame:
        f = ttk.Frame(self.notebook, padding=12)
        ttk.Label(f, wraplength=580, justify="left", text=(
            "Use this if the sign-in window cannot be used.\n"
            "1. Sign in to Notion in Chrome or Edge.\n"
            "2. Press F12 → Application → Cookies → https://app.notion.com (or www.notion.so).\n"
            "3. Copy the value of token_v2 (and optionally notion_user_id) below.\n\n"
            "Treat this token like a password: it gives full access to your Notion account."
        )).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Button(f, text="Open Notion in my browser",
                   command=lambda: webbrowser.open("https://app.notion.com")).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=8)
        ttk.Label(f, text="token_v2").grid(row=2, column=0, sticky="w", padx=(0, 8))
        self.token_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.token_var, show="•", width=60).grid(row=2, column=1, sticky="ew")
        ttk.Label(f, text="notion_user_id").grid(row=3, column=0, sticky="w", padx=(0, 8), pady=(6, 0))
        self.user_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.user_var, width=60).grid(row=3, column=1, sticky="ew", pady=(6, 0))
        ttk.Label(f, text="optional — only needed if you are signed in to several accounts",
                  style="Muted.TLabel").grid(row=4, column=1, sticky="w")
        f.columnconfigure(1, weight=1)
        return f

    def _integration_tab(self) -> ttk.Frame:
        f = ttk.Frame(self.notebook, padding=12)
        ttk.Label(f, wraplength=580, justify="left", text=(
            "Uses the official Notion API. This needs an internal integration token (ntn_… or secret_…) "
            "created by a workspace owner, and the pages you want must be shared with that integration "
            "(••• → Connections).\n\nGuests cannot create integrations in someone else’s workspace, so you "
            "would need to ask the workspace owner for one. Otherwise use Sign in with Notion."
        )).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(f, text="Integration token").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=(10, 0))
        self.integration_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.integration_var, show="•", width=60).grid(
            row=1, column=1, sticky="ew", pady=(10, 0))
        f.columnconfigure(1, weight=1)
        return f

    # -------------------------------------------------------- browser login
    def _start_browser_login(self) -> None:
        if self._helper and self._helper.poll() is None:
            return
        self.browser_btn.state(["disabled"])
        self.browser_status.configure(text="Waiting for you to sign in in the Notion window…")
        # The helper reports through a private temp file: a windowed .exe may have no stdout.
        fd, out_file = tempfile.mkstemp(prefix="notion-login-", suffix=".json")
        os.close(fd)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self._helper = subprocess.Popen(helper_command(out_file), stdout=subprocess.DEVNULL,
                                            stderr=subprocess.PIPE, text=True, creationflags=flags,
                                            cwd=str(Path(__file__).resolve().parents[2]))
        except OSError as exc:
            os.remove(out_file)
            self._browser_failed(f"Could not open the sign-in window: {exc}")
            return
        helper = self._helper

        def wait() -> None:
            _, err = helper.communicate()
            try:
                session = json.loads(Path(out_file).read_text(encoding="utf-8") or "{}")
            except (OSError, ValueError):
                session = {}
            finally:
                try:
                    os.remove(out_file)
                except OSError:
                    pass
            self.runner.queue.put((self._on_browser_result, (session, err or "")))

        threading.Thread(target=wait, daemon=True).start()

    def _on_browser_result(self, session: dict, err: str) -> None:
        if not self.winfo_exists():
            return
        if not session.get("token"):
            detail = err.strip().splitlines()[-1] if err.strip() else ""
            self._browser_failed("The sign-in window was closed before signing in."
                                 + (f"\n{detail}" if detail else ""))
            return
        creds = Credentials(MODE_SESSION, session["token"], session.get("user_id", ""), session.get("host", ""))
        self.browser_status.configure(text="Signed in — checking the session…")
        self._verify(creds, on_fail=lambda exc: self._browser_failed(f"Notion did not accept the session: {exc}"))

    def _browser_failed(self, message: str) -> None:
        self.browser_status.configure(text=message)
        self.browser_btn.state(["!disabled"])

    # --------------------------------------------------------------- continue
    def _credentials_from_tab(self) -> Optional[Credentials]:
        index = self.notebook.index("current")
        if index == 0:
            self._start_browser_login()
            return None
        if index == 1:
            token = self.token_var.get().strip()
            if not token:
                messagebox.showinfo("Token required", "Paste your token_v2 value.", parent=self)
                return None
            return Credentials(MODE_SESSION, token, self.user_var.get().strip())
        token = self.integration_var.get().strip()
        if not token:
            messagebox.showinfo("Token required", "Paste the integration token.", parent=self)
            return None
        return Credentials(MODE_INTEGRATION, token)

    def _on_continue(self) -> None:
        creds = self._credentials_from_tab()
        if creds:
            self._verify(creds, on_fail=lambda exc: messagebox.showwarning(
                "Sign-in failed", f"Notion did not accept these credentials.\n\n{exc}", parent=self))

    def _verify(self, creds: Credentials, on_fail) -> None:
        self.continue_btn.state(["disabled"])
        self.continue_btn.configure(text="Checking…")

        def ok(name: str) -> None:
            self.credentials = creds
            self.display_name = name
            self.destroy()

        def fail(exc: Exception) -> None:
            if not self.winfo_exists():
                return
            self.continue_btn.state(["!disabled"])
            self.continue_btn.configure(text="Continue")
            on_fail(exc)

        self.runner.run(lambda: make_source(creds).whoami(), on_done=ok, on_failed=fail, lock=None)

    def _cancel(self) -> None:
        if self._helper and self._helper.poll() is None:
            self._helper.terminate()
        self.credentials = None
        self.destroy()

    def open_guide(self) -> None:
        """Show the guide on top of this (modal) window, then take the input grab back."""
        if not self._open_guide_window:
            return
        window = self._open_guide_window(self)
        window.select_section("Sign in")
        window.show()
        if self.winfo_exists():
            self.grab_set()

    @property
    def remember_me(self) -> bool:
        return self.remember.get()

    def show(self) -> Optional[Credentials]:
        """Block until the dialog closes; returns the verified credentials, if any."""
        self.wait_window(self)
        return self.credentials
