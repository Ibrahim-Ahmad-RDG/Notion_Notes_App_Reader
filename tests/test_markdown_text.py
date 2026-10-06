from notion_feed_reader.export.markdown import blocks_to_md
from notion_feed_reader.markdown_text import expand_markdown, parse_inline, parse_markdown
from notion_feed_reader.models import Block, RichText, plain_text


def para(text, **kw):
    return Block(type="paragraph", rich_text=[RichText(text, **kw)])


def test_inline_styles():
    runs = parse_inline("Fixed **warrant sync** in `dw-api`, see [DW-12](https://jira/DW-12) and *notes* ~~old~~")
    styled = {r.text: r for r in runs}
    assert styled["warrant sync"].bold
    assert styled["dw-api"].code
    assert styled["DW-12"].href == "https://jira/DW-12"
    assert styled["notes"].italic
    assert styled["old"].strike
    assert plain_text(runs) == "Fixed warrant sync in dw-api, see DW-12 and notes old"


def test_inline_leaves_ordinary_text_alone():
    for text in ("5 * 3 * 2", "file_name_v2.py", "snake_case_name", "a*b", "price: $5", "2026-10-06"):
        assert plain_text(parse_inline(text)) == text
    assert plain_text(parse_inline(r"\*not italic\*")) == "*not italic*"


def test_nested_inline():
    runs = parse_inline("**bold and *italic* inside**")
    assert [(r.text, r.bold, r.italic) for r in runs] == [
        ("bold and ", True, False), ("italic", True, True), (" inside", True, False)]


def test_parse_release_note_document():
    doc = """## DW 2.4.0

Release date: **2026-09-30**

### Fixes
- Warrant status sync
  - nested detail
- [x] Migrated DB
1. step one
2. step two

> Note: deploy after 18:00

| Ticket | Status |
|--------|--------|
| DW-12  | Done \\| shipped |

```sql
SELECT 1;
```
---"""
    blocks = parse_markdown(doc)
    assert [b.type for b in blocks] == [
        "heading_2", "paragraph", "heading_3", "bulleted_list_item", "to_do",
        "numbered_list_item", "numbered_list_item", "quote", "table", "code", "divider"]
    assert blocks[3].children[0].rich_text[0].text == "nested detail"
    assert blocks[4].checked
    assert plain_text(blocks[8].rows[1][1]) == "Done | shipped"
    assert blocks[9].language == "sql" and plain_text(blocks[9].rich_text) == "SELECT 1;"


def test_expand_joins_markdown_lines_stored_as_separate_paragraphs():
    # How Notion stores a pasted block of Markdown: one paragraph per line.
    blocks = [para("## Fixes"), para("- one"), para("- two"), para("Plain prose after the list."),
              para("| A | B |"), para("|---|---|"), para("| 1 | 2 |")]
    out = expand_markdown(blocks)
    assert [b.type for b in out] == ["heading_2", "bulleted_list_item", "bulleted_list_item",
                                     "paragraph", "table"]
    assert out[4].rows[1][0][0].text == "1"


def test_expand_fence_across_paragraphs_and_markdown_code_block():
    blocks = [para("```"), para("- not a list"), para("```"),
              Block(type="code", rich_text=[RichText("# Title\n- item")], language="Markdown"),
              Block(type="code", rich_text=[RichText("# comment")], language="Python")]
    out = expand_markdown(blocks)
    assert [b.type for b in out] == ["code", "heading_1", "bulleted_list_item", "code"]
    assert plain_text(out[0].rich_text) == "- not a list"
    assert out[3].language == "Python"


def test_expand_keeps_native_formatting_and_does_not_mutate():
    native = Block(type="bulleted_list_item", rich_text=[RichText("already bold", bold=True),
                                                         RichText(" and **pasted bold**")])
    original = [native, para("No markdown here.")]
    out = expand_markdown(original)
    assert out[0].rich_text[0].bold and out[0].rich_text[0].text == "already bold"
    assert any(r.bold and r.text == "pasted bold" for r in out[0].rich_text)
    assert out[1].rich_text[0].text == "No markdown here."
    assert native.rich_text[1].text == " and **pasted bold**"  # original untouched


def test_expanded_blocks_export_as_real_markdown():
    md = blocks_to_md(expand_markdown([para("- **Fixed** sync"), para("- Added `retry`")]))
    assert md == "- **Fixed** sync\n- Added `retry`"
