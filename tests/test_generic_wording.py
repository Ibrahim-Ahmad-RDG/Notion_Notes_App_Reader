"""The app, its guide and its docs must stay generic: usable for any Notion workspace or project.

Project- or organisation-specific names must not appear in anything shipped or documented.
(Test data in tests/ may use realistic names.) The internal storage id "NotionDWFeedReader"
is allowed: it is not shown to users and changing it would lose their saved data.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = re.compile(r"altodata|digital[ -]?warrants?|\bDW\b|\bwarrants?\b", re.IGNORECASE)
CHECKED = sorted(
    [p for p in (ROOT / "notion_feed_reader").rglob("*") if p.suffix in (".py", ".md")]
    + [ROOT / "README.md", ROOT / "run.bat", ROOT / "run_tk.bat"]
    + list((ROOT / "tools").glob("*.py")) + list((ROOT / "packaging").glob("*.py"))
)


@pytest.mark.parametrize("path", CHECKED, ids=lambda p: str(p.relative_to(ROOT)))
def test_no_project_specific_names(path):
    text = path.read_text(encoding="utf-8").replace("NotionDWFeedReader", "")
    found = sorted({m.group(0) for m in FORBIDDEN.finditer(text)})
    assert not found, f"{path.name} mentions {found}"
