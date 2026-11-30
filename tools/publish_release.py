"""Publish the current version as a GitHub release: its CHANGELOG notes, with the builds from dist/ attached.

Run after the release is merged, tagged and pushed, and after `python tools/build_exe.py`:

    python tools/publish_release.py            # the version in notion_feed_reader/__init__.py
    python tools/publish_release.py --dry-run  # show what would be published

Needs the GitHub CLI (`winget install GitHub.cli`, then `gh auth login`). If the release already
exists, its notes are updated and the builds replaced.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def release_notes(version: str, changelog: str) -> str:
    """The CHANGELOG section of ``version``, headed by its release date."""
    parts = re.split(r"^## \[([^\]]+)\] - (\S+)\s*$", changelog, flags=re.M)
    for i in range(1, len(parts), 3):
        if parts[i] == version:
            return f"Released {parts[i + 1]}.\n\n{parts[i + 2].strip()}\n"
    raise SystemExit(f"CHANGELOG.md has no section for {version}")


WINDOWS_BUILDS = ("NotionNotesReader.exe", "NotionNotesReader-Qt-{v}.zip")
MAC_BUILDS = ("NotionNotesReader-macOS-{v}.zip", "NotionNotesReader-Qt-macOS-{v}.zip")


def builds(version: str, dist: Path, require_mac: bool = False) -> list[Path]:
    """The files to attach: the Windows builds (always) and the macOS builds (when built, or required)."""
    windows = [dist / n.format(v=version) for n in WINDOWS_BUILDS]
    mac = [dist / n.format(v=version) for n in MAC_BUILDS]
    required = windows + (mac if require_mac else [])
    missing = [p.name for p in required if not p.is_file()]
    if missing:
        raise SystemExit(f"Not in {dist}: {', '.join(missing)}. Build first: python tools/build_exe.py")
    return windows + [p for p in mac if p.is_file()]


def main() -> None:
    from notion_feed_reader import __version__

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", default=__version__)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--dist", type=Path, default=ROOT / "dist", help="where the builds are (default dist/)")
    ap.add_argument("--require-mac", action="store_true", help="fail unless the macOS builds are there too")
    args = ap.parse_args()
    tag = f"v{args.version}"
    notes = release_notes(args.version, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    files = builds(args.version, args.dist, args.require_mac)
    if args.dry_run:
        print(f"Release {tag}\n\n{notes}\nAttach: " + ", ".join(p.name for p in files))
        return
    gh = shutil.which("gh")
    if not gh:
        raise SystemExit("The GitHub CLI is not installed: winget install GitHub.cli, then gh auth login")
    if subprocess.run(["git", "ls-remote", "--exit-code", "--tags", "origin", tag], cwd=ROOT,
                      capture_output=True).returncode != 0:
        raise SystemExit(f"{tag} is not on GitHub yet: git push origin {tag}")
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(notes)
    exists = subprocess.run([gh, "release", "view", tag], cwd=ROOT, capture_output=True).returncode == 0
    if exists:
        subprocess.run([gh, "release", "edit", tag, "--notes-file", f.name], cwd=ROOT, check=True)
        subprocess.run([gh, "release", "upload", tag, *map(str, files), "--clobber"], cwd=ROOT, check=True)
    else:
        subprocess.run([gh, "release", "create", tag, *map(str, files), "--title", f"Notion Notes Reader {tag}",
                        "--notes-file", f.name, "--verify-tag"], cwd=ROOT, check=True)
    Path(f.name).unlink(missing_ok=True)
    print(f"Published {tag} with " + ", ".join(p.name for p in files))


if __name__ == "__main__":
    main()
