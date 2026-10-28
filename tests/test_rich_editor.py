"""The PyQt6 note editor: notes load formatted, read back unchanged, and Markdown typed by hand formats."""
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6.QtWebEngineWidgets")

from PyQt6 import QtWebEngineWidgets  # noqa: E402,F401  (must precede QApplication)
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtGui import QTextCursor  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from notion_feed_reader.markdown_text import parse_markdown  # noqa: E402
from notion_feed_reader.models import Block, RichText  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication(sys.argv[:1])


def _editor(app):
    from notion_feed_reader.ui.rich_editor import RichNoteEdit
    return RichNoteEdit()


SAMPLE = ("## Fixes\n\nSome **bold**, *italic*, ~~gone~~, `code` and a [link](https://example.com).\n\n"
          "- Sync\n  - nested item\n- Login\n\n1. first\n2. second\n\n- [x] tested\n- [ ] released\n\n"
          "> quoted text\n\n> 💡 Deploy after 18:00\n\n```python\na = 1\nb = 2\n```\n\n---\n\n"
          "| Ticket | Status |\n| --- | --- |\n| DW-1 | Done |\n")


def _shape(blocks):
    return [(b.type, "".join(r.text for r in b.rich_text), [_shape(b.children)] if b.children else []) for b in blocks]


def test_a_note_reads_back_as_it_was_loaded(app):
    ed = _editor(app)
    original = parse_markdown(SAMPLE)
    ed.set_blocks(original)
    back = ed.blocks()
    assert _shape(back) == _shape(original)
    para = back[1].rich_text
    formatted = [r for r in para if r.bold or r.italic or r.strike or r.code or r.href]
    assert "".join(r.text for r in para).startswith("Some bold, italic")
    assert [(r.text, r.bold, r.italic, r.strike, r.code, r.href) for r in formatted] == [
        ("bold", True, False, False, False, None),
        ("italic", False, True, False, False, None), ("gone", False, False, True, False, None),
        ("code", False, False, False, True, None), ("link", False, False, False, False, "https://example.com")]
    todo = [b for b in back if b.type == "to_do"]
    assert [t.checked for t in todo] == [True, False]
    code = next(b for b in back if b.type == "code")
    assert code.language == "python" and code.rich_text[0].text == "a = 1\nb = 2"
    callout = next(b for b in back if b.type == "callout")
    assert callout.icon == "💡" and callout.rich_text[0].text == "Deploy after 18:00"
    table = next(b for b in back if b.type == "table")
    assert table.has_header_row and [["".join(r.text for r in c) for c in row] for row in table.rows] == \
        [["Ticket", "Status"], ["DW-1", "Done"]]


def test_line_breaks_in_a_paragraph_become_paragraphs(app):
    ed = _editor(app)
    ed.set_blocks([Block(type="paragraph", rich_text=[RichText("one\ntwo")])])
    assert _shape(ed.blocks()) == [("paragraph", "one", []), ("paragraph", "two", [])]


def _type(ed, text):
    for ch in text:
        if ch == "\n":
            QTest.keyClick(ed, Qt.Key.Key_Return)
        else:
            QTest.keyClicks(ed, ch)


def test_markdown_typed_by_hand_is_formatted(app):
    ed = _editor(app)
    ed.show()
    _type(ed, "## Release\nIntro with **bold** and `code` done\n- one\ntwo\n\n1. first\n[] task\n")
    _type(ed, "> wise words\n\n```\nprint(1)\n")
    blocks = ed.blocks()
    kinds = [(b.type, "".join(r.text for r in b.rich_text)) for b in blocks]
    assert kinds[:7] == [("heading_2", "Release"), ("paragraph", "Intro with bold and code done"),
                         ("bulleted_list_item", "one"), ("bulleted_list_item", "two"),
                         ("numbered_list_item", "first"), ("to_do", "task"), ("quote", "wise words")]
    intro = blocks[1].rich_text
    assert any(r.bold and r.text == "bold" for r in intro) and any(r.code and r.text == "code" for r in intro)
    assert blocks[-1].type == "code" and blocks[-1].rich_text[0].text.startswith("print(1)")
    ed.close()


def test_toolbar_actions(app):
    ed = _editor(app)
    ed.setPlainText("Title line")
    ed.moveCursor(QTextCursor.MoveOperation.Start)
    ed.apply("h1")
    ed.moveCursor(QTextCursor.MoveOperation.End)
    ed.textCursor().insertBlock()
    ed.apply("divider")
    ed.apply("link", url="https://notion.so")
    ed.apply("image", url="https://example.com/a.png")
    kinds = [b.type for b in ed.blocks()]
    assert kinds[0] == "heading_1" and "divider" in kinds and "image" in kinds
    assert any(r.href == "https://notion.so" for b in ed.blocks() for r in b.rich_text)


def test_pictures_from_the_computer_and_the_clipboard(app, tmp_path, monkeypatch):
    """Pictures added from a file, or pasted, become image blocks pointing at a file (uploaded on save)."""
    import tempfile
    from PyQt6.QtCore import QMimeData, QUrl
    from PyQt6.QtGui import QImage
    from notion_feed_reader.ui.remote_images import ImageLoader
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    ed = _editor(app)
    ed.set_image_loader(ImageLoader())
    image = QImage(40, 20, QImage.Format.Format_RGB32)
    image.fill(0x3366CC)
    pic = tmp_path / "chart.png"
    image.save(str(pic))
    ed.apply("image", url=QUrl.fromLocalFile(str(pic)).toString())
    mime = QMimeData()
    mime.setImageData(image)
    assert ed.canInsertFromMimeData(mime)
    ed.insertFromMimeData(mime)
    urls = [b.url for b in ed.blocks() if b.type == "image"]
    assert len(urls) == 2 and urls[0] == pic.as_uri()
    assert urls[1].startswith("file:") and "Pasted picture" in urls[1]
    from notion_feed_reader import images
    assert images.local_path(urls[1]).is_file()
