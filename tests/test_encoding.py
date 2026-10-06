"""Guard against source files being re-saved with the wrong encoding.

Reading a UTF-8 file as Windows-1252 and writing it back turns "…" into "â€¦"
and emoji into "ðŸ…" sequences, which then show up in the GUI.
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MOJIBAKE = ("â€", "Ã©", "Ã¨", "ðŸ", "Â·", "Â ")
FILES = sorted(
    p for pattern in ("notion_feed_reader/**/*.py", "tests/*.py", "*.md")
    for p in ROOT.glob(pattern)
    if p.name != "test_encoding.py"
)


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_no_mojibake(path):
    text = path.read_text(encoding="utf-8")
    found = [m for m in MOJIBAKE if m in text]
    assert not found, f"{path.name} looks double-encoded (contains {found})"
