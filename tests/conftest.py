import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def private_folders(tmp_path_factory, monkeypatch):
    """Keep tests out of the real app data and Documents folders (change-log snapshots, logs, error log)."""
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("APPDATA", str(home / "AppData"))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    return home
