"""Updates (Tkinter edition): the notification bar, the "new version" window and the checks behind them.

What happens when a new version is found follows Settings → Updates (see notion_feed_reader.updates):
tell you, download it and ask, or download it and install it when you close the app.
"""
from __future__ import annotations

import tkinter as tk
import webbrowser
from dataclasses import replace
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable, Optional

from notion_feed_reader import __version__, updates
from notion_feed_reader.markdown_text import strip_markdown
from notion_feed_reader.tk_ui import theming
from notion_feed_reader.tk_ui.dialogs import ProgressDialog, _Modal
from notion_feed_reader.tk_ui.tasks import TaskRunner

EDITION = "tk"


class UpdateBanner(ttk.Frame):
    """A slim bar along the top of the window: "Version 2.9.0 is available", What's new, Install, ×."""

    def __init__(self, master, before: Callable[[], tk.Misc]) -> None:
        super().__init__(master, style="Banner.TFrame", padding=(14, 6, 8, 6))
        self._before = before
        self.text = ttk.Label(self, style="Banner.TLabel")
        self.text.pack(side="left", fill="x", expand=True)
        self.close_btn = ttk.Button(self, text="✕", width=3, command=self.hide, style="Banner.TButton")
        self.close_btn.pack(side="right")
        self.action = ttk.Button(self, text="Install", style="Accent.TButton")
        self.action.pack(side="right", padx=(6, 6))
        self.whats_new = ttk.Button(self, text="What's new", style="Banner.TButton")
        self.whats_new.pack(side="right")

    def show(self) -> None:
        if not self.winfo_manager():
            self.pack(side="top", fill="x", before=self._before())

    def hide(self) -> None:
        self.pack_forget()

    @property
    def shown(self) -> bool:
        return bool(self.winfo_manager())


class UpdateWindow(_Modal):
    """A new version: its release notes, and Install / Skip this version / Later."""

    INSTALL, SKIP, LATER = 1, 2, 0

    def __init__(self, master, release: updates.Release, *, can_install: bool, ready: bool = False) -> None:
        super().__init__(master, "Update available")
        self.resizable(True, True)
        self.choice = self.LATER
        th = theming.current()
        ttk.Label(self.body, text=f"Notion Notes Reader {release.version} is available. You have {__version__}.",
                  font=(theming.ui_family(), 11, "bold"), wraplength=520).pack(anchor="w")
        if release.published:
            ttk.Label(self.body, text=f"Released {release.published}.", style="Muted.TLabel").pack(anchor="w")
        box = ttk.Frame(self.body)
        box.pack(fill="both", expand=True, pady=10)
        text = tk.Text(box, wrap="word", width=70, height=16, relief="flat", borderwidth=0, padx=10, pady=8,
                       background=th.surface, foreground=th.text, font=(theming.ui_family(), 10))
        sb = ttk.Scrollbar(box, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.insert("1.0", _plain_notes(updates.notes_text(release)))
        text.configure(state="disabled")
        ttk.Label(self.body, wraplength=520, style="Muted.TLabel",
                  text="The app closes, updates itself and opens again. Your settings, sign-in and saved notes "
                       "are kept." if can_install else
                       "This copy runs from the source code, so it cannot update itself: get the new version "
                       "from the release page.").pack(anchor="w")
        buttons = ttk.Frame(self.body)
        buttons.pack(fill="x", pady=(12, 0))
        ttk.Button(buttons, text="Skip this version", command=lambda: self._done(self.SKIP)).pack(side="left")
        ttk.Button(buttons, text=("Install now" if ready else "Download and install") if can_install
                   else "Open the release page", style="Accent.TButton",
                   command=lambda: self._done(self.INSTALL)).pack(side="right")
        ttk.Button(buttons, text="Later", command=lambda: self._done(self.LATER)).pack(side="right", padx=(0, 6))
        self.bind("<Escape>", lambda _e: self._done(self.LATER))
        self._place()

    def _done(self, choice: int) -> None:
        self.choice = choice
        self.destroy()

    def show(self) -> int:
        self.wait_window(self)
        return self.choice


def _plain_notes(markdown: str) -> str:
    """Release notes for a plain text box: headings and bullets kept readable, Markdown marks removed."""
    lines = []
    for line in markdown.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("#"):
            lines.append(stripped.lstrip("#").strip().upper())
        elif stripped.startswith(("- ", "* ")):
            indent = "    " * ((len(line) - len(stripped)) // 2)
            lines.append(f"{indent}• {strip_markdown(stripped[2:])}")
        else:
            lines.append(strip_markdown(line) if line.strip() else "")
    return "\n".join(lines)


class UpdateController:
    """Checks for, downloads and installs updates for the main window (see the PyQt6 edition's twin)."""

    def __init__(self, root: tk.Misc, banner: UpdateBanner, *, get_prefs: Callable, save_prefs: Callable,
                 quit_app: Callable[[], None], runner: TaskRunner, status: Callable[[str], None]) -> None:
        self.root, self.banner = root, banner
        self.get_prefs, self.save_prefs, self.quit_app = get_prefs, save_prefs, quit_app
        self.runner, self.status = runner, status
        self.release: Optional[updates.Release] = None
        self.downloaded: Optional[Path] = None
        self.install_on_close = False
        self.restart_after = False
        self.script: Optional[Path] = None
        self.checking = False
        self.downloading = False
        banner.whats_new.configure(command=self.show_release)
        banner.action.configure(command=self._banner_action)

    # ---------------------------------------------------------------- checks
    def auto_check(self) -> None:
        p = self.get_prefs()
        if updates.last_install_failed():
            messagebox.showwarning("Update", "The last update could not be installed, so this version was kept. "
                                   "Try again from Help → Check for updates.", parent=self.root)
        if updates.due(p.update_check, p.update_last_check):
            self.check(manual=False)

    def check(self, manual: bool = True) -> None:
        if self.checking:
            return
        self.checking = True
        skipped = self.get_prefs().update_skipped
        if manual:
            self.status("Checking for updates…")

        def ok(result: updates.CheckResult) -> None:
            self.checking = False
            self._record(update_last_check=updates.now_iso())
            self.status("")
            self.release = result.release if result.newer else None
            if not result.newer:
                if manual:
                    messagebox.showinfo("Check for updates", f"You have the latest version ({__version__}).",
                                        parent=self.root)
                return
            if result.skipped and not manual:
                return
            self._found(manual)

        def fail(exc: Exception) -> None:
            self.checking = False
            self.status("")
            if manual:
                messagebox.showwarning("Check for updates", str(exc), parent=self.root)

        self.runner.run(updates.check, skipped, on_done=ok, on_failed=fail, lock=None)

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
        if action == "install":
            self.install_on_close = True
        self._show_banner()
        if action != "install":
            self.show_release()

    # ---------------------------------------------------------------- banner
    def _show_banner(self) -> None:
        r = self.release
        if not r:
            return
        if self.install_on_close and self.downloaded:
            text, action = f"Version {r.version} is downloaded and installs when you close the app.", "Restart now"
        elif self.downloaded:
            text, action = f"Version {r.version} is ready to install.", "Install"
        else:
            text = f"Version {r.version} is available (you have {__version__})."
            action = "Install" if updates.can_install() else "Download"
        self.banner.text.configure(text=text)
        self.banner.action.configure(text=action)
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
        choice = UpdateWindow(self.root, r, can_install=updates.can_install(), ready=bool(self.downloaded)).show()
        if choice == UpdateWindow.SKIP:
            self._record(update_skipped=r.version)
            self.install_on_close = False
            self.banner.hide()
        elif choice == UpdateWindow.INSTALL:
            if updates.can_install():
                self.install_now()
            else:
                webbrowser.open(r.url)

    # ---------------------------------------------------------------- download and install
    def _download(self, then: Callable[[], None], dialog: Optional[ProgressDialog] = None) -> None:
        r = self.release
        asset = updates.asset_for(r, EDITION) if r else None
        if not asset:
            if dialog:
                dialog.destroy()
                messagebox.showwarning("Update", "This release has no download for this edition yet. Get it from "
                                       "the release page instead.", parent=self.root)
                webbrowser.open(r.url if r else updates.RELEASES_PAGE)
            return
        if self.downloading:
            return
        self.downloading = True

        def run(progress, cancelled):
            return updates.download(asset, progress=lambda d, t: progress(d, t, ""), cancelled=cancelled)

        def on_progress(done: int, total: int, _text: str) -> None:
            mb = f"{done / 2 ** 20:.1f} of {total / 2 ** 20:.1f} MB"
            if dialog and dialog.winfo_exists():
                dialog.update_progress(done, total, f"Downloading version {r.version}… {mb}")
            elif total:
                self.status(f"Downloading version {r.version}… {done * 100 // total}%")

        def ok(path) -> None:
            self.downloading = False
            self.downloaded = Path(path)
            self.status("")
            if dialog and dialog.winfo_exists():
                dialog.destroy()
            then()

        def fail(exc: Exception) -> None:
            self.downloading = False
            self.status("")
            if dialog and dialog.winfo_exists():
                dialog.destroy()
                messagebox.showwarning("Update", str(exc), parent=self.root)

        task = self.runner.run(run, on_done=ok, on_failed=fail, on_progress=on_progress, report_progress=True,
                               lock=None)
        if dialog:
            dialog._on_cancel = task.cancel

    def install_now(self) -> None:
        if not self.release:
            return
        if not self.downloaded:
            dialog = ProgressDialog(self.root, "Update", on_cancel=lambda: None)
            self._download(then=self.install_now, dialog=dialog)
            return
        try:
            self.script = updates.prepare_install(self.downloaded, EDITION, restart=True)
        except (updates.UpdateError, OSError) as exc:
            messagebox.showwarning("Update", str(exc), parent=self.root)
            return
        self.restart_after = True
        self.install_on_close = True
        self.root.after(0, self.quit_app)

    def on_close(self) -> None:
        """The app is closing: start the installer if an update is waiting for it."""
        if not (self.install_on_close and self.downloaded and updates.can_install()):
            return
        try:
            updates.launch(self.script or updates.prepare_install(self.downloaded, EDITION,
                                                                  restart=self.restart_after))
        except (updates.UpdateError, OSError):
            pass

    def _record(self, **changes) -> None:
        self.save_prefs(replace(self.get_prefs(), **changes))
