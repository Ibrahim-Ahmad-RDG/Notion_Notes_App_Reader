"""The Tkinter note editor: notes load formatted, read back unchanged, and Markdown typed by hand formats."""
import sys
import tkinter as tk

import pytest

from tests.conftest import new_tk_root

from notion_feed_reader.markdown_text import parse_markdown
from notion_feed_reader.models import Block, RichText

SAMPLE = ("## Fixes\n\nSome **bold**, *italic*, ~~gone~~, `code` and a [link](https://example.com).\n\n"
          "- Sync\n  - nested item\n- Login\n\n1. first\n2. second\n\n- [x] tested\n- [ ] released\n\n"
          "> quoted text\n\n> 💡 Deploy after 18:00\n\n```python\na = 1\nb = 2\n```\n\n---\n\n"
          "| Ticket | Status |\n| --- | --- |\n| DW-1 | Done |\n\n![image](https://example.com/a.png)\n")


@pytest.fixture
def editor():
    try:
        root = new_tk_root()
    except tk.TclError as exc:
        if sys.platform == "win32":
            raise
        pytest.skip(f"Tk not available: {exc}")
    root.withdraw()
    from notion_feed_reader.tk_ui.rich_editor import TkRichEditor
    ed = TkRichEditor(root)
    ed.pack()
    yield ed
    root.destroy()


def _shape(blocks):
    return [(b.type, "".join(r.text for r in b.rich_text), _shape(b.children)) for b in blocks]


class Key:
    def __init__(self, char, keysym=None):
        self.char, self.keysym, self.state = char, keysym or char, 0


def _type(ed, text):
    for ch in text:
        if ch == "\n":
            ed._on_enter(None)
        else:
            ed._on_key(Key(ch, "space" if ch == " " else None))


def test_a_note_reads_back_as_it_was_loaded(editor):
    original = parse_markdown(SAMPLE)
    editor.set_blocks(original)
    back = editor.blocks()
    assert _shape(back) == _shape(original)
    runs = [r for r in back[1].rich_text if r.bold or r.italic or r.strike or r.code or r.href]
    assert [(r.text, r.bold, r.italic, r.strike, r.code, r.href) for r in runs] == [
        ("bold", True, False, False, False, None), ("italic", False, True, False, False, None),
        ("gone", False, False, True, False, None), ("code", False, False, False, True, None),
        ("link", False, False, False, False, "https://example.com")]
    assert [b.checked for b in back if b.type == "to_do"] == [True, False]
    code = next(b for b in back if b.type == "code")
    assert code.language == "python" and code.rich_text[0].text == "a = 1\nb = 2"
    table = next(b for b in back if b.type == "table")
    assert table.has_header_row and len(table.rows) == 2
    assert next(b for b in back if b.type == "image").url == "https://example.com/a.png"
    text = editor.text.get("1.0", "end")
    assert "•  Sync" in text and "1.  first" in text and "2.  second" in text and "☑  tested" in text


def test_markdown_typed_by_hand_is_formatted(editor):
    editor.set_blocks([])
    _type(editor, "## Release\nIntro with **bold** and `code` done\n- one\ntwo\n\n1. first\n[] task\n")
    _type(editor, "> wise words\n\n```\nprint(1)\n")
    blocks = editor.blocks()
    kinds = [(b.type, "".join(r.text for r in b.rich_text)) for b in blocks]
    assert kinds[:7] == [("heading_2", "Release"), ("paragraph", "Intro with bold and code done"),
                         ("bulleted_list_item", "one"), ("bulleted_list_item", "two"),
                         ("numbered_list_item", "first"), ("to_do", "task"), ("quote", "wise words")]
    intro = blocks[1].rich_text
    assert any(r.bold and r.text == "bold" for r in intro) and any(r.code and r.text == "code" for r in intro)
    assert blocks[-1].type == "code" and blocks[-1].rich_text[0].text.startswith("print(1)")


def test_toolbar_actions_and_check_boxes(editor):
    editor.set_blocks([Block(type="paragraph", rich_text=[RichText("Title line")])])
    editor.text.mark_set("insert", "1.3")
    editor.apply("h1")
    editor.apply("divider")
    editor.apply("todo")
    _type(editor, "check me")
    editor.apply("image", url="https://example.com/a.png")
    editor.text.tag_add("sel", "1.0", "1.5")
    editor.apply("bold")
    blocks = editor.blocks()
    assert [b.type for b in blocks] == ["heading_1", "divider", "to_do", "image"]
    assert blocks[0].rich_text[0].text == "Title" and blocks[0].rich_text[0].bold
    todo_line = next(n for n in range(1, 6) if editor._line_kind(n) == "todo")
    editor.set_line_kind(todo_line, "done")  # what clicking the box does
    assert next(b for b in editor.blocks() if b.type == "to_do").checked


def test_icons_are_png_images_in_the_theme_colour():
    """The drawn line icons: valid RGBA PNGs coloured per theme, one stored mask per size."""
    import base64
    import zlib
    from notion_feed_reader.tk_ui.icon_data import MASKS, SIZES
    from notion_feed_reader.tk_ui.icons import png
    for name, sizes in MASKS.items():
        assert set(sizes) == set(SIZES), name
        mask = zlib.decompress(base64.b64decode(sizes[16]))
        assert len(mask) == 16 * 16 and (max(mask) > 150 or name == "blank"), name  # something is drawn
    data = png("#00782f", bytes([0, 255, 128, 64]), 2)
    assert data[:1] == bytes([0x89]) and data[1:4] == b"PNG" and b"IHDR" in data and b"IEND" in data


def test_menu_commands_get_icons_by_name():
    from notion_feed_reader.icon_shapes import menu_icon
    assert menu_icon("Open in Notion") == "external" and menu_icon("Copy link") == "link"
    assert menu_icon("Copy title") == "copy" and menu_icon("&Export…") == "export"
    assert menu_icon("Bulleted list") == "bullet" and menu_icon("Bold") == "" and menu_icon("Heading 1") == ""


def test_tk_menus_take_the_theme(editor):
    """Popup menus are drawn in the theme's colours, with icons beside commands that have one."""
    import tkinter as tk
    from notion_feed_reader import themes
    from notion_feed_reader.tk_ui import theming
    from notion_feed_reader.tk_ui.icons import Icons
    root = editor.winfo_toplevel()
    icons = Icons(root)
    icons.refresh(themes.DARK)
    theming.set_icons(icons)
    try:
        menu = tk.Menu(root, tearoff=False)
        menu.add_command(label="Open in Notion")
        menu.add_command(label="Bold")
        theming.style_menu(menu, themes.DARK)
        assert str(menu.cget("background")) == themes.DARK.surface
        assert str(menu.cget("activebackground")) == themes.DARK.accent_tint
        assert menu.entrycget(0, "image") and menu.entrycget(1, "image")  # a blank one keeps labels aligned
    finally:
        theming.set_icons(None)
