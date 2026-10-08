"""Word (.docx) export: open the written files again with python-docx and check what Word will show."""
import pytest

docx = pytest.importorskip("docx")

from notion_feed_reader.export import ExportOptions, run_export, write_per_entry, write_single  # noqa: E402
from notion_feed_reader.models import Block, Entry, RichText  # noqa: E402
from tests.fakes import FakeSource  # noqa: E402


def _entry():
    return Entry(
        id="e1", title="**Version** 2.4.0", url="https://www.notion.so/e1",
        properties={"Version": "2.4.0", "Status": "Done", "Description": "## Fixes\n- **Sync** bug\n- Login [T-9](https://t/9)"},
        property_types={"Version": "text", "Status": "status", "Description": "text"},
        blocks=[
            Block(type="heading_1", rich_text=[RichText("What's new")]),
            Block(type="paragraph", rich_text=[RichText("See "), RichText("the ticket", href="https://t/1"),
                                               RichText(" and "), RichText("code", code=True)]),
            Block(type="bulleted_list_item", rich_text=[RichText("bold", bold=True)],
                  children=[Block(type="bulleted_list_item", rich_text=[RichText("nested")])]),
            Block(type="numbered_list_item", rich_text=[RichText("first")]),
            Block(type="numbered_list_item", rich_text=[RichText("second")]),
            Block(type="to_do", rich_text=[RichText("done")], checked=True),
            Block(type="quote", rich_text=[RichText("quoted")]),
            Block(type="callout", icon="💡", rich_text=[RichText("heads up")]),
            Block(type="code", rich_text=[RichText("SELECT 1;")], language="SQL"),
            Block(type="divider"),
            Block(type="table", has_header_row=True,
                  rows=[[[RichText("Ticket")], [RichText("Status")]], [[RichText("T-1")], [RichText("Done")]]]),
        ])


def _texts(doc):
    return [p.text for p in doc.paragraphs]


def test_single_document(tmp_path):
    path = write_single(tmp_path / "notes", "docx", "Release Notes", [_entry(), _entry()],
                        property_order=["Version", "Status", "Description"], source_url="https://www.notion.so/db")
    assert path.suffix == ".docx"
    doc = docx.Document(str(path))
    texts = _texts(doc)
    styles = {p.text: p.style.name for p in doc.paragraphs}
    assert texts[0] == "Release Notes" and styles["Release Notes"] == "Title"
    contents = texts.index("Contents")
    item = doc.paragraphs[contents + 1]
    assert (item.text, item.style.name) == ("Version 2.4.0", "List Number")  # contents list, Markdown removed
    headings = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
    assert headings == ["Contents", "Version 2.4.0", "Version 2.4.0"]
    assert styles["What's new"] == "Heading 2"  # body headings sit below the note's Heading 1
    assert styles["bold"] == "List Bullet" and styles["nested"] == "List Bullet 2"
    assert "1.\tfirst" in texts and "2.\tsecond" in texts and "☑\tdone" in texts
    assert styles["quoted"] == "Quote" and "💡  heads up" in texts and "SELECT 1;" in texts
    xml = doc.element.xml
    assert xml.count("<w:hyperlink") >= 4  # links in text, properties ("Open in Notion"), source
    # Fields table (first note): Description's Markdown is formatted, not shown as syntax.
    props = doc.tables[0]
    assert [props.cell(i, 0).text for i in range(4)] == ["Version", "Status", "Description", "Notion"]
    desc = props.cell(2, 1)
    assert [p.text for p in desc.paragraphs][:3] == ["Fixes", "Sync bug", "Login T-9"]
    assert "##" not in desc.text and "**" not in desc.text
    # Content table with a bold header row.
    content = doc.tables[1]
    assert content.cell(0, 0).text == "Ticket" and content.cell(1, 1).text == "Done"
    assert content.cell(0, 0).paragraphs[0].runs[0].bold


def test_one_file_per_note_with_index(tmp_path):
    files = write_per_entry(tmp_path / "out", "docx", "Release Notes", [_entry()])
    assert [f.name for f in files] == ["Index.docx", "Version 2.4.0.docx"]
    index = docx.Document(str(files[0]))
    assert "Version 2.4.0.docx" in index.part.rels[next(iter(
        r for r in index.part.rels if index.part.rels[r].reltype.endswith("/hyperlink")))].target_ref
    note = docx.Document(str(files[1]))
    assert note.paragraphs[0].style.name == "Title" and note.paragraphs[0].text == "Version 2.4.0"


def test_run_export_docx(tmp_path):
    src = FakeSource()
    feed = src.load_feed("db")
    paths = run_export(src, feed, feed.entries, ExportOptions(fmt="docx"), tmp_path / "x.docx")
    doc = docx.Document(str(paths[0]))
    assert "Release 1.2.0" in [p.text for p in doc.paragraphs]
    assert "Change in Release 1.2.0" in "\n".join(p.text for p in doc.paragraphs)
