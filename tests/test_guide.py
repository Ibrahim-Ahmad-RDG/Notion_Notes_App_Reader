import struct

from notion_feed_reader.guide import GUIDE_FILE, image_files, load_guide


def test_guide_structure():
    guide = load_guide()
    titles = [s.title for s in guide.sections]
    assert guide.title == "Getting started with Notion Notes Reader"
    assert titles[0] == "Introduction"
    for expected in ("Step 1: Start the app", "Step 2: Sign in to Notion", "Step 3: Find your notes",
                     "Step 5: Write and edit notes", "Step 7: Export to Markdown, HTML or Word",
                     "Step 9: See what changed (change logs)", "Troubleshooting", "Keyboard shortcuts"):
        assert expected in titles
    sign_in = next(s for s in guide.sections if s.title.startswith("Step 2"))
    subheadings = [b.rich_text[0].text for b in sign_in.blocks if b.type == "heading_3"]
    assert subheadings == ["Option A: Sign in with Notion (recommended)", "Option B: Session token",
                           "Option C: Integration token", "Keep me signed in"]


def test_guide_screenshots_exist_and_fit():
    files = image_files(load_guide())
    assert len(files) == 7
    for f in files:
        data = f.read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n", f
        width, height = struct.unpack(">II", data[16:24])
        assert width <= 760 and height > 100, f


def test_guide_mentions_only_real_labels():
    text = GUIDE_FILE.read_text(encoding="utf-8")
    # Labels that exist in the app (guards against the guide drifting from the UI).
    for label in ("Open Notion sign-in window…", "Keep me signed in on this computer", "Refresh workspaces",
                  "+ Add filter", "Tick shown", "Continue to sign in", "Restore defaults",
                  "Change logs…", "Open folder", "Write a log even when nothing changed"):
        assert label in text
