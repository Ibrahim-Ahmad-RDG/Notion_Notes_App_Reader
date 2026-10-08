"""Small JSON settings store (Tk has no QSettings equivalent)."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from notion_feed_reader import STORAGE_ID


def app_data_dir() -> Path:
    base = os.environ.get("APPDATA") or os.path.join(Path.home(), ".config")
    path = Path(base) / STORAGE_ID
    path.mkdir(parents=True, exist_ok=True)
    return path


class Settings:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (app_data_dir() / "tk_settings.json")
        try:
            self.data: dict[str, Any] = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value
        self._write()

    def remove(self, key: str) -> None:
        if self.data.pop(key, None) is not None:
            self._write()

    def _write(self) -> None:
        try:
            self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        except OSError:
            pass
