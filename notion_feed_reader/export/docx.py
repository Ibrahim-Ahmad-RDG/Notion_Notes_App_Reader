"""Render feeds and entries as Word documents (.docx) with python-docx.

Uses Word's built-in styles (Title, Heading 1-4, List Bullet, Quote, Table
Grid) so the result looks native, shows up in Word's Navigation pane and
follows the reader's Word theme. Links are real hyperlinks; code blocks and
callouts are shaded paragraphs.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

from docx import Document
from docx.enum.text import WD_BREAK
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from notion_feed_reader.markdown_text import is_text_property, property_blocks, strip_markdown
from notion_feed_reader.models import Block, Entry, RichText, plain_text

CODE_FONT = "Consolas"
LINK_COLOUR = "0563C1"
CODE_SHADING = "F2F2F2"
CALLOUT_SHADING = "F1F0EC"
INDENT_PT = 18
BULLET_STYLES = ("List Bullet", "List Bullet 2", "List Bullet 3")
LIST_TYPES = ("bulleted_list_item", "numbered_list_item", "to_do")


# --------------------------------------------------------------- low level
def _shade(paragraph, fill: str) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    p_pr.append(shd)


def _bottom_border(paragraph) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for key, value in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "BFBFBF")):
        bottom.set(qn(key), value)
    borders.append(bottom)
    p_pr.append(borders)


def _format_run(run, rt: RichText) -> None:
    run.bold = rt.bold or None
    run.italic = rt.italic or None
    run.underline = rt.underline or None
    run.font.strike = rt.strike or None
    if rt.code:
        run.font.name = CODE_FONT
        run.font.size = Pt(9.5)


def _hyperlink(paragraph, url: str, rt: RichText) -> None:
    """Word has no hyperlink API in python-docx: build the w:hyperlink element."""
    r_id = paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), r_id)
    run = OxmlElement("w:r")
    r_pr = OxmlElement("w:rPr")
    colour = OxmlElement("w:color")
    colour.set(qn("w:val"), LINK_COLOUR)
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    r_pr.extend([colour, underline])
    for flag, tag in ((rt.bold, "w:b"), (rt.italic, "w:i"), (rt.strike, "w:strike")):
        if flag:
            r_pr.append(OxmlElement(tag))
    if rt.code:
        fonts = OxmlElement("w:rFonts")
        fonts.set(qn("w:ascii"), CODE_FONT)
        fonts.set(qn("w:hAnsi"), CODE_FONT)
        r_pr.append(fonts)
    run.append(r_pr)
    text = OxmlElement("w:t")
    text.text = rt.text
    text.set(qn("xml:space"), "preserve")
    run.append(text)
    link.append(run)
    paragraph._p.append(link)


def add_runs(paragraph, parts: list[RichText]) -> None:
    for rt in parts:
        if not rt.text:
            continue
        if rt.href:
            _hyperlink(paragraph, rt.href, rt)
            continue
        lines = rt.text.split("\n")
        for n, line in enumerate(lines):
            run = paragraph.add_run(line)
            _format_run(run, rt)
            if n < len(lines) - 1:
                run.add_break(WD_BREAK.LINE)


def _style(container, name: str):
    """A paragraph style if the template has it (python-docx's default template has them all)."""
    try:
        return container.part.document.styles[name] if hasattr(container, "part") else name
    except KeyError:
        return None


# ------------------------------------------------------------------ blocks
class _Writer:
    """Writes blocks into a Document or a table cell (both have add_paragraph / add_table)."""

    def __init__(self, container, heading_offset: int = 0) -> None:
        self.c = container
        self.heading_offset = heading_offset

    def para(self, style: Optional[str] = None, indent: int = 0):
        p = self.c.add_paragraph()
        if style:
            try:
                p.style = style
            except KeyError:
                pass
        if indent:
            p.paragraph_format.left_indent = Pt(INDENT_PT * indent)
        return p

    def blocks(self, blocks: list[Block], level: int = 0) -> None:
        number = 0
        prev = None
        for b in blocks:
            number = number + 1 if (b.type == "numbered_list_item" and prev == "numbered_list_item") else 1
            self.block(b, level, number)
            prev = b.type

    def block(self, b: Block, level: int, number: int) -> None:
        if b.type.startswith("heading_"):
            n = min(4, int(b.type[-1]) + self.heading_offset)
            p = self.para(f"Heading {n}")
            add_runs(p, b.rich_text)
            self.blocks(b.children, level)
        elif b.type == "bulleted_list_item":
            p = self.para(BULLET_STYLES[min(level, len(BULLET_STYLES) - 1)])
            add_runs(p, b.rich_text)
            self.blocks(b.children, level + 1)
        elif b.type in ("numbered_list_item", "to_do", "toggle"):
            # Numbers and boxes are written as text: Word numbering would continue across lists.
            marker = {"numbered_list_item": f"{number}.", "toggle": "▸"}.get(
                b.type, "☑" if b.checked else "☐")
            p = self.para(indent=level + 1)
            p.paragraph_format.first_line_indent = Pt(-INDENT_PT)
            p.add_run(f"{marker}\t")
            add_runs(p, [RichText(r.text, r.bold, r.italic, True if b.type == "to_do" and b.checked else r.strike,
                                  r.underline, r.code, r.href) for r in b.rich_text])
            self.blocks(b.children, level + 1)
        elif b.type == "paragraph":
            if b.rich_text:
                add_runs(self.para(indent=level), b.rich_text)
            self.blocks(b.children, level + 1)
        elif b.type == "quote":
            p = self.para("Quote", indent=level)
            add_runs(p, b.rich_text)
            self.blocks(b.children, level + 1)
        elif b.type == "callout":
            p = self.para(indent=level)
            _shade(p, CALLOUT_SHADING)
            if b.icon:
                p.add_run(b.icon + "  ")
            add_runs(p, b.rich_text)
            self.blocks(b.children, level + 1)
        elif b.type in ("code", "equation"):
            p = self.para(indent=level)
            _shade(p, CODE_SHADING)
            run = p.add_run(plain_text(b.rich_text))
            run.font.name = CODE_FONT
            run.font.size = Pt(9.5)
        elif b.type == "divider":
            _bottom_border(self.para())
        elif b.type == "table":
            self.table(b)
        elif b.type in ("image", "file", "bookmark", "embed", "child_page", "child_database"):
            icon = {"image": "🖼", "file": "📎", "bookmark": "🔗", "embed": "🔗",
                    "child_page": "📄", "child_database": "🗃"}[b.type]
            label = plain_text(b.rich_text if b.type.startswith("child_") else b.caption) or b.url or "link"
            p = self.para(indent=level)
            p.add_run(icon + "  ")
            add_runs(p, [RichText(label, href=b.url or None)])
        elif b.rich_text:
            add_runs(self.para(indent=level), b.rich_text)

    def table(self, b: Block) -> None:
        if not b.rows:
            return
        width = max(len(r) for r in b.rows)
        table = self.c.add_table(rows=len(b.rows), cols=width)
        try:
            table.style = "Table Grid"
        except KeyError:
            pass
        for r, row in enumerate(b.rows):
            for c in range(width):
                cell = table.cell(r, c)
                parts = row[c] if c < len(row) else []
                if b.has_header_row and r == 0:
                    parts = [RichText(p.text, True, p.italic, p.strike, p.underline, p.code, p.href) for p in parts]
                add_runs(cell.paragraphs[0], parts)
        self.c.add_paragraph()


# ------------------------------------------------------------------ entries
def _properties(doc, entry: Entry, include_properties: bool, property_order: Optional[list[str]],
                interpret_markdown: bool) -> None:
    names = [n for n in (property_order or list(entry.properties))
             if include_properties and entry.properties.get(n, "")]
    rows: list[tuple[str, object]] = [(n, n) for n in names]
    if entry.last_edited_time:
        rows.append(("Last edited", entry.last_edited_time.strftime("%Y-%m-%d %H:%M UTC")))
    if entry.url:
        rows.append(("Notion", RichText("Open in Notion", href=entry.url)))
    if not rows:
        return
    table = doc.add_table(rows=len(rows), cols=2)
    try:
        table.style = "Light List Accent 1"
    except KeyError:
        table.style = "Table Grid"
    for i, (label, value) in enumerate(rows):
        name_cell, value_cell = table.cell(i, 0), table.cell(i, 1)
        name_run = name_cell.paragraphs[0].add_run(label)
        name_run.font.color.rgb = RGBColor(0x5F, 0x66, 0x70)
        para = value_cell.paragraphs[0]
        if isinstance(value, RichText):
            add_runs(para, [value])
        elif label in names and is_text_property(entry.property_types.get(label)):
            blocks = property_blocks(entry.properties[label], entry.rich_properties.get(label), interpret_markdown)
            if len(blocks) == 1 and blocks[0].type == "paragraph" and not blocks[0].children:
                add_runs(para, blocks[0].rich_text)
            else:
                para._p.getparent().remove(para._p)  # replace the empty first paragraph with the blocks
                _Writer(value_cell, heading_offset=2).blocks(blocks)
        elif label in names:
            para.add_run(entry.properties[label])
        else:
            para.add_run(str(value))
    doc.add_paragraph()


def _entry(doc, entry: Entry, heading_level: int, include_properties: bool,
           property_order: Optional[list[str]], interpret_markdown: bool) -> None:
    title = strip_markdown(entry.title) if interpret_markdown else entry.title
    doc.add_heading(title, level=heading_level)
    _properties(doc, entry, include_properties, property_order, interpret_markdown)
    if entry.blocks:
        _Writer(doc, heading_offset=heading_level).blocks(entry.blocks)


def _new_document(title: str):
    doc = Document()
    doc.core_properties.title = title
    doc.core_properties.author = "Notion Notes Reader"
    return doc


def write_feed(path: Path, title: str, entries: list[Entry], include_properties: bool = True,
               property_order: Optional[list[str]] = None, source_url: str = "",
               interpret_markdown: bool = True) -> Path:
    doc = _new_document(title)
    doc.add_heading(title, level=0)
    info = doc.add_paragraph()
    info.add_run(f"Exported {datetime.now():%Y-%m-%d %H:%M} from Notion · {len(entries)} note(s)").italic = True
    if source_url:
        info.add_run(" · ")
        add_runs(info, [RichText("source", italic=True, href=source_url)])
    if len(entries) > 1:
        doc.add_heading("Contents", level=1)
        for e in entries:
            doc.add_paragraph(strip_markdown(e.title) if interpret_markdown else e.title, style="List Number")
    for n, e in enumerate(entries):
        if n or len(entries) > 1:
            doc.add_page_break()
        _entry(doc, e, 1, include_properties, property_order, interpret_markdown)
    doc.save(str(path))
    return path


def write_entry(path: Path, entry: Entry, include_properties: bool = True,
                property_order: Optional[list[str]] = None, interpret_markdown: bool = True) -> Path:
    title = strip_markdown(entry.title) if interpret_markdown else entry.title
    doc = _new_document(title)
    _entry(doc, entry, 0, include_properties, property_order, interpret_markdown)
    doc.save(str(path))
    return path


def write_index(path: Path, title: str, files: list[tuple[str, str]], source_url: str = "") -> Path:
    """An index document linking to the per-note documents (relative links: keep them together)."""
    doc = _new_document(title)
    doc.add_heading(title, level=0)
    if source_url:
        add_runs(doc.add_paragraph(), [RichText("Source in Notion", href=source_url)])
    for label, filename in files:
        add_runs(doc.add_paragraph(style="List Bullet"), [RichText(label, href=filename)])
    doc.save(str(path))
    return path
