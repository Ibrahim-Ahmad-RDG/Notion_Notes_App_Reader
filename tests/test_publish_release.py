"""The GitHub release notes come from the version's CHANGELOG section."""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("publish_release", Path(__file__).parent.parent / "tools" / "publish_release.py")
publish_release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publish_release)

CHANGELOG = """# Changelog

## [2.1.0] - 2026-11-02

### Added
- Something new.

## [2.0.0] - 2026-11-01

### Fixed
- Something old.
"""


def test_release_notes_are_the_versions_changelog_section():
    assert publish_release.release_notes("2.1.0", CHANGELOG) == "Released 2026-11-02.\n\n### Added\n- Something new.\n"
    assert "Something old" in publish_release.release_notes("2.0.0", CHANGELOG)
    with pytest.raises(SystemExit):
        publish_release.release_notes("9.9.9", CHANGELOG)


def test_every_version_in_the_changelog_has_notes():
    text = (Path(__file__).parent.parent / "CHANGELOG.md").read_text(encoding="utf-8")
    from notion_feed_reader import __version__
    assert publish_release.release_notes(__version__, text).strip()


def test_windows_builds_are_required_and_mac_builds_attached_when_built(tmp_path):
    for name in ("NotionNotesReader.exe", "NotionNotesReader-Qt-2.1.0.zip"):
        (tmp_path / name).write_bytes(b"x")
    assert [p.name for p in publish_release.builds("2.1.0", tmp_path)] == [
        "NotionNotesReader.exe", "NotionNotesReader-Qt-2.1.0.zip"]
    with pytest.raises(SystemExit, match="macOS"):
        publish_release.builds("2.1.0", tmp_path, require_mac=True)
    for name in ("NotionNotesReader-macOS-2.1.0.zip", "NotionNotesReader-Qt-macOS-2.1.0.zip"):
        (tmp_path / name).write_bytes(b"x")
    assert len(publish_release.builds("2.1.0", tmp_path, require_mac=True)) == 4


def test_each_system_downloads_its_own_build():
    from notion_feed_reader.updates import asset_name
    assert asset_name("tk", "2.1.0", "win32") == "NotionNotesReader.exe"
    assert asset_name("qt", "2.1.0", "win32") == "NotionNotesReader-Qt-2.1.0.zip"
    assert asset_name("tk", "2.1.0", "darwin") == "NotionNotesReader-macOS-2.1.0.zip"
    assert asset_name("qt", "2.1.0", "darwin") == "NotionNotesReader-Qt-macOS-2.1.0.zip"

