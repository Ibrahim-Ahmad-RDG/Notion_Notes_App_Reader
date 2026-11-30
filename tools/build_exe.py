"""Build the app with PyInstaller, on Windows or macOS (build on each system for its own builds).

    python tools/build_exe.py            # both editions
    python tools/build_exe.py tk         # Tkinter edition only
    python tools/build_exe.py qt         # PyQt6 edition only

Output (in dist/) on Windows:
    NotionNotesReader.exe                         Tkinter edition, single file
    NotionNotesReader-Qt/NotionNotesReader-Qt.exe PyQt6 edition, folder (QtWebEngine is too
                                            large to unpack from one file on every start)
    NotionNotesReader-Qt-<version>.zip            the PyQt6 folder, zipped for sharing

on macOS (app bundles, zipped with ditto so the frameworks' links survive):
    NotionNotesReader-macOS-<version>.zip         NotionNotesReader.app (Tkinter edition)
    NotionNotesReader-Qt-macOS-<version>.zip      NotionNotesReader-Qt.app (PyQt6 edition)

Requires: pip install pyinstaller (plus requirements.txt / requirements-tk.txt).
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from notion_feed_reader import APP_NAME, __version__  # noqa: E402

BUILD = ROOT / "build"
ICON = ROOT / "notion_feed_reader" / "assets" / "app.ico"
ASSETS = f"{ROOT / 'notion_feed_reader' / 'assets'}{os.pathsep}notion_feed_reader/assets"
MAC = sys.platform == "darwin"
BUNDLE_ID = "io.github.notion-notes-reader"

VERSION_TEMPLATE = """
VSVersionInfo(
  ffi=FixedFileInfo(filevers=({v}, 0), prodvers=({v}, 0), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', ''),
      StringStruct('FileDescription', '{desc}'),
      StringStruct('FileVersion', '{dotted}'),
      StringStruct('InternalName', '{name}'),
      StringStruct('OriginalFilename', '{name}.exe'),
      StringStruct('ProductName', '{product}'),
      StringStruct('ProductVersion', '{dotted}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def version_file(name: str, desc: str) -> str:
    parts = [int(p) for p in __version__.split(".")[:3]]
    BUILD.mkdir(exist_ok=True)
    path = BUILD / f"{name}-version.txt"
    path.write_text(VERSION_TEMPLATE.format(
        v=", ".join(str(p) for p in parts), dotted=__version__, name=name, desc=desc, product=APP_NAME,
    ), encoding="utf-8")
    return str(path)


def common(name: str, desc: str) -> list[str]:
    # Windows gets a version resource; macOS a bundle identifier (PyInstaller turns the .ico into .icns).
    platform = (["--osx-bundle-identifier", f"{BUNDLE_ID}.{name.lower()}"] if MAC
                else ["--version-file", version_file(name, desc)])
    return [
        "--noconfirm", "--clean", "--windowed",
        "--name", name,
        "--icon", str(ICON),
        "--add-data", ASSETS,
        *platform,
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(BUILD),
        "--specpath", str(BUILD),
        # keyring discovers its OS backends dynamically
        "--collect-submodules", "keyring.backends",
        "--hidden-import", "truststore",
        # python-docx needs its built-in Word template (default.docx) for Word export
        "--collect-data", "docx",
    ]


def build_tk() -> None:
    import PyInstaller.__main__
    PyInstaller.__main__.run(common("NotionNotesReader", f"{APP_NAME} (Tkinter)") + [
        "--onedir" if MAC else "--onefile",  # a macOS app is a bundle (folder) anyway
        "--collect-submodules", "webview",
        "--exclude-module", "PyQt6",
        "--exclude-module", "PyQt5",
        str(ROOT / "packaging" / "tk_main.py"),
    ])
    if MAC:
        zip_app("NotionNotesReader", f"NotionNotesReader-macOS-{__version__}.zip")


def build_qt() -> None:
    import shutil

    import PyInstaller.__main__
    PyInstaller.__main__.run(common("NotionNotesReader-Qt", f"{APP_NAME} (PyQt6)") + [
        "--onedir",
        "--exclude-module", "PyQt5",
        "--exclude-module", "webview",
        str(ROOT / "packaging" / "qt_main.py"),
    ])
    if MAC:
        zip_app("NotionNotesReader-Qt", f"NotionNotesReader-Qt-macOS-{__version__}.zip")
        return
    # The folder build is easier to share as one zip.
    dist = ROOT / "dist"
    archive = shutil.make_archive(str(dist / f"NotionNotesReader-Qt-{__version__}"), "zip",
                                  root_dir=dist, base_dir="NotionNotesReader-Qt")
    print(f"Zipped PyQt6 edition: {archive}")


def zip_app(name: str, archive: str) -> None:
    """Zip dist/<name>.app with ditto, which keeps the symbolic links inside Qt's frameworks
    (Python's zipfile would turn them into copies and break the app)."""
    dist = ROOT / "dist"
    target = dist / archive
    target.unlink(missing_ok=True)
    subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(dist / f"{name}.app"),
                    str(target)], check=True)
    print(f"Zipped {name}.app: {target}")


def main(argv: list[str]) -> int:
    which = set(argv) or {"tk", "qt"}
    if "tk" in which:
        build_tk()
    if "qt" in which:
        build_qt()
    print(f"\nBuilt {APP_NAME} {__version__} -> {ROOT / 'dist'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
