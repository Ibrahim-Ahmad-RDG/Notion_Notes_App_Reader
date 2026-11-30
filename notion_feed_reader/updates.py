"""Updates, shared by both editions: find out whether a newer version is on GitHub, download it, install it.

The latest release is read from GitHub's public API (nothing about you or your Notion account is sent;
the Notion session is never used here). Each release carries both builds:

    NotionNotesReader.exe                   Tkinter edition, a single file
    NotionNotesReader-Qt-<version>.zip      PyQt6 edition, a folder

Installing only works in the built app (the .exe): a small script waits for the app to close, copies the
new version over the old one and, if asked, starts it again. Downloads are only taken from this
project's own GitHub releases, and their size (and SHA-256, when GitHub gives it) must match.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional

import requests

from notion_feed_reader import __version__

REPO = "Ibrahim-Ahmad-RDG/Notion_Notes_App_Reader"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
DOWNLOAD_PREFIX = f"https://github.com/{REPO}/releases/download/"
TIMEOUT = 15

# How often to look for a new version, and what to do when there is one (Settings → Updates).
CHECKS: list[tuple[str, str]] = [
    ("startup", "Every time the app starts"),
    ("daily", "Once a day"),
    ("weekly", "Once a week"),
    ("never", "Never (only when I choose Help → Check for updates)"),
]
ACTIONS: list[tuple[str, str]] = [
    ("notify", "Tell me, and let me choose when to install"),
    ("download", "Download it, then ask me to install"),
    ("install", "Download it and install when I close the app"),
]
EDITIONS = ("tk", "qt")


class UpdateError(Exception):
    """Checking, downloading or installing an update failed; the message says why, in plain words."""


@dataclass
class Asset:
    name: str
    url: str
    size: int
    sha256: str = ""  # from GitHub's "digest" ("sha256:…"), when it has one


@dataclass
class Release:
    version: str
    tag: str
    url: str          # the release's page on GitHub
    notes: str        # Markdown, from the CHANGELOG
    published: str    # YYYY-MM-DD
    assets: list[Asset] = field(default_factory=list)


# ------------------------------------------------------------------ versions
def parse_version(text: str) -> tuple[int, ...]:
    """'v2.10.1' → (2, 10, 1); anything after the numbers (e.g. '-beta') is ignored."""
    m = re.match(r"\s*v?(\d+(?:\.\d+)*)", text or "")
    return tuple(int(p) for p in m.group(1).split(".")) if m else ()


def is_newer(candidate: str, current: str = __version__) -> bool:
    a, b = parse_version(candidate), parse_version(current)
    width = max(len(a), len(b))
    return bool(a) and a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


# ------------------------------------------------------------------ when to check
def due(check: str, last_check: str, now: Optional[datetime] = None) -> bool:
    """Whether an automatic check is due: ``check`` is one of CHECKS, ``last_check`` an ISO time or ""."""
    if check == "never":
        return False
    if check == "startup" or not last_check:
        return True
    try:
        last = datetime.fromisoformat(last_check)
    except ValueError:
        return True
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    return now - last >= (timedelta(days=7) if check == "weekly" else timedelta(days=1))


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def checked_text(last_check: str) -> str:
    """'Last checked 2026-11-30 14:05' in local time, or 'Not checked yet'."""
    try:
        when = datetime.fromisoformat(last_check).astimezone()
    except (TypeError, ValueError):
        return "Not checked yet"
    return "Last checked " + when.strftime("%Y-%m-%d %H:%M")


# ------------------------------------------------------------------ GitHub
def _headers() -> dict:
    return {"Accept": "application/vnd.github+json", "User-Agent": f"NotionNotesReader/{__version__}"}


def release_from_json(data: dict) -> Release:
    assets = []
    for a in data.get("assets") or []:
        digest = str(a.get("digest") or "")
        assets.append(Asset(name=str(a.get("name", "")), url=str(a.get("browser_download_url", "")),
                            size=int(a.get("size") or 0),
                            sha256=digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else ""))
    tag = str(data.get("tag_name", ""))
    return Release(version=tag.lstrip("v"), tag=tag, url=str(data.get("html_url") or RELEASES_PAGE),
                   notes=str(data.get("body") or ""), published=str(data.get("published_at") or "")[:10],
                   assets=assets)


def fetch_latest(get: Callable = requests.get) -> Release:
    """The newest published release (drafts and pre-releases are left out by GitHub)."""
    try:
        r = get(LATEST_URL, headers=_headers(), timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise UpdateError(f"Could not reach GitHub to check for updates: {exc.__class__.__name__}.") from exc
    if r.status_code == 404:
        raise UpdateError("No releases have been published yet.")
    if r.status_code == 403:
        raise UpdateError("GitHub is limiting how often updates can be checked. Try again in an hour.")
    if r.status_code != 200:
        raise UpdateError(f"GitHub answered {r.status_code} when checking for updates.")
    try:
        return release_from_json(r.json())
    except (ValueError, TypeError) as exc:
        raise UpdateError("GitHub's answer could not be read.") from exc


@dataclass
class CheckResult:
    release: Optional[Release]
    newer: bool       # a newer version than this one is out
    skipped: bool     # … but it is the version the user chose to skip

    @property
    def offer(self) -> bool:
        """Whether to tell the user (an automatic check stays quiet about a skipped version)."""
        return self.newer and not self.skipped


def check(skipped_version: str = "", current: str = __version__, get: Callable = requests.get) -> CheckResult:
    release = fetch_latest(get)
    newer = is_newer(release.version, current)
    return CheckResult(release, newer, newer and release.version == skipped_version.lstrip("v"))


# ------------------------------------------------------------------ download
def asset_name(edition: str, version: str, platform: str = sys.platform) -> str:
    """The release file for an edition on this system (see tools/build_exe.py)."""
    if platform == "darwin":
        return f"NotionNotesReader{'-Qt' if edition == 'qt' else ''}-macOS-{version}.zip"
    return "NotionNotesReader.exe" if edition == "tk" else f"NotionNotesReader-Qt-{version}.zip"


def asset_for(release: Release, edition: str, platform: str = sys.platform) -> Optional[Asset]:
    name = asset_name(edition, release.version, platform)
    return next((a for a in release.assets if a.name == name), None)


def updates_dir() -> Path:
    from notion_feed_reader.errors import log_dir
    return log_dir() / "updates"


def download(asset: Asset, folder: Optional[Path] = None, progress: Callable[[int, int], None] = lambda _d, _t: None,
             get: Callable = requests.get, cancelled: Callable[[], bool] = lambda: False) -> Path:
    """Download ``asset`` into ``folder`` (the app's updates folder), checking its size and SHA-256."""
    if not asset.url.startswith(DOWNLOAD_PREFIX):
        raise UpdateError("The download is not from this app's GitHub releases, so it was not downloaded.")
    folder = folder or updates_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / asset.name
    if target.is_file() and target.stat().st_size == asset.size and _sha_ok(target, asset.sha256):
        return target  # downloaded before
    part = target.with_name(target.name + ".part")
    digest = hashlib.sha256()
    done = 0
    try:
        with get(asset.url, headers={"User-Agent": _headers()["User-Agent"]}, stream=True, timeout=TIMEOUT) as r:
            if r.status_code != 200:
                raise UpdateError(f"GitHub answered {r.status_code} when downloading the update.")
            with open(part, "wb") as f:
                for chunk in r.iter_content(chunk_size=1 << 16):
                    if cancelled():
                        raise UpdateError("The download was cancelled.")
                    f.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    progress(done, asset.size)
    except requests.RequestException as exc:
        part.unlink(missing_ok=True)
        raise UpdateError(f"The download stopped: {exc.__class__.__name__}. Try again later.") from exc
    except UpdateError:
        part.unlink(missing_ok=True)
        raise
    if asset.size and done != asset.size:
        part.unlink(missing_ok=True)
        raise UpdateError("The download was incomplete. Try again later.")
    if asset.sha256 and digest.hexdigest() != asset.sha256:
        part.unlink(missing_ok=True)
        raise UpdateError("The downloaded file did not match GitHub's checksum, so it was thrown away.")
    os.replace(part, target)
    return target


def _sha_ok(path: Path, sha256: str) -> bool:
    if not sha256:
        return True
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest() == sha256


# ------------------------------------------------------------------ install
def can_install() -> bool:
    """Only the built app can replace itself; from source, updates are downloaded from the release page."""
    return bool(getattr(sys, "frozen", False)) and sys.platform == "win32"


def install_target(edition: str, executable: Optional[str] = None) -> Path:
    """What gets replaced: the .exe (Tkinter) or the folder holding the .exe and _internal (PyQt6)."""
    exe = Path(executable or sys.executable)
    return exe if edition == "tk" else exe.parent


def prepare_install(downloaded: Path, edition: str, *, restart: bool, executable: Optional[str] = None,
                    pid: Optional[int] = None) -> Path:
    """Unpack the update if needed and write the script that installs it once this app has closed.

    Returns the script; ``launch(script)`` starts it. The PyQt6 folder is copied over the installed one
    (files are replaced, none deleted), so a damaged download never leaves the app half removed."""
    exe = Path(executable or sys.executable)
    pid = pid or os.getpid()
    work = downloaded.parent
    if edition == "qt":
        unpacked = work / downloaded.stem
        if unpacked.exists():
            import shutil
            shutil.rmtree(unpacked, ignore_errors=True)
        try:
            with zipfile.ZipFile(downloaded) as z:
                bad = [n for n in z.namelist() if n.startswith(("/", "\\")) or ".." in Path(n).parts]
                if bad:
                    raise UpdateError("The update's zip file looks wrong, so it was not installed.")
                z.extractall(unpacked)
        except zipfile.BadZipFile as exc:
            raise UpdateError("The downloaded update is damaged. Try again.") from exc
        inner = unpacked / "NotionNotesReader-Qt"
        source = inner if inner.is_dir() else unpacked
        if not (source / exe.name).is_file():
            raise UpdateError("The update does not contain the app, so it was not installed.")
        copy = f'robocopy "{source}" "{exe.parent}" /E /R:5 /W:1 /NFL /NDL /NJH /NJS /NP >nul\r\n' \
               f'if errorlevel 8 goto failed\r\n'
    else:
        # The .exe can stay locked for a moment after the app closes: retry for up to 30 seconds.
        copy = (f':copy\r\ncopy /y "{downloaded}" "{exe}" >nul && goto copied\r\n'
                'set /a tries+=1\r\n'
                'if %tries% geq 30 goto failed\r\n'
                'timeout /t 1 /nobreak >nul\r\n'
                'goto copy\r\n'
                ':copied\r\n')
    start = f'start "" "{exe}"\r\n' if restart else ""
    log = work / "install.log"
    script = work / "install-update.cmd"
    script.write_text(
        "@echo off\r\n"
        "setlocal\r\n"
        "set tries=0\r\n"
        ":wait\r\n"
        f'tasklist /fi "PID eq {pid}" 2>nul | find "{pid}" >nul\r\n'
        "if not errorlevel 1 (timeout /t 1 /nobreak >nul & goto wait)\r\n"
        + copy +
        f'echo installed > "{log}"\r\n'
        + start +
        "goto end\r\n"
        ":failed\r\n"
        f'echo failed > "{log}"\r\n'
        + (f'start "" "{exe}"\r\n' if restart else "") +
        ":end\r\n"
        'del "%~f0"\r\n',
        encoding="utf-8")
    return script


def launch(script: Path) -> None:
    """Run the install script in the background, without a console window; it waits for this app to close."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen(["cmd", "/c", str(script)], creationflags=flags, close_fds=True,
                     cwd=str(script.parent))


def last_install_failed() -> bool:
    """Whether the last install script reported a failure (the log is removed once read)."""
    log = updates_dir() / "install.log"
    try:
        failed = log.read_text(encoding="utf-8", errors="replace").strip() == "failed"
        log.unlink()
        return failed
    except OSError:
        return False


def notes_text(release: Release, limit: int = 4000) -> str:
    """The release notes for showing in the app."""
    text = release.notes.strip() or "No release notes."
    return text if len(text) <= limit else text[:limit].rstrip() + "…"
