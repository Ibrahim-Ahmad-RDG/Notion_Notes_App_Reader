"""Formatted-as-you-type note editor (PyQt6 edition).

The text is edited as rich text, the way Evernote does it: headings, lists, to-dos, quotes, code
blocks, tables and links show formatted while typing. Markdown typed by hand ("## ", "- ", "1. ",
"[] ", "> ", "**bold**", "`code`", "```" + Enter, "---" + Enter) turns into formatting as you type.

Loading uses Qt's Markdown import; saving walks the document and builds the app's Block model
directly (Qt's Markdown export drops formatting and re-wraps lines, so it is not used).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import (QAction, QFont, QImage, QKeySequence, QTextBlockFormat, QTextCharFormat, QTextCursor,
                         QTextDocument, QTextFormat, QTextImageFormat, QTextListFormat, QTextTableFormat)
from PyQt6.QtWidgets import QFileDialog, QInputDialog, QMenu, QTextEdit

from notion_feed_reader import images
from notion_feed_reader.export.markdown import blocks_to_md
from notion_feed_reader.models import Block, RichText
from notion_feed_reader.ui.remote_images import RemoteImagesMixin

MD = QTextDocument.MarkdownFeature.MarkdownDialectGitHub
P = QTextFormat.Property
LINE_SEPARATOR = " "

# (key, label, shortcut) for the toolbar and the right-click Insert / Format menus; "" = separator.
FORMAT_ACTIONS = [("bold", "Bold", "Ctrl+B"), ("italic", "Italic", "Ctrl+I"),
                  ("strike", "Strikethrough", "Ctrl+Shift+X"), ("code", "Inline code", "Ctrl+Shift+C"),
                  ("link", "Link…", "Ctrl+K")]
BLOCK_ACTIONS = [("h1", "Heading 1", "Ctrl+1"), ("h2", "Heading 2", "Ctrl+2"), ("h3", "Heading 3", "Ctrl+3"),
                 ("text", "Normal text", "Ctrl+0"), ("", "", ""),
                 ("bullet", "Bulleted list", "Ctrl+Shift+8"), ("number", "Numbered list", "Ctrl+Shift+7"),
                 ("todo", "To-do list", "Ctrl+Shift+9"), ("", "", ""),
                 ("quote", "Quote", ""), ("callout", "Callout", ""), ("codeblock", "Code block", ""),
                 ("table", "Table", ""), ("divider", "Divider", ""), ("image", "Image from computer…", ""),
                 ("image_link", "Image from a link…", "")]
TOOLBAR = [("bold", "B"), ("italic", "I"), ("strike", "S"), ("code", "</>"), ("link", "🔗"), ("", ""),
           ("h1", "H1"), ("h2", "H2"), ("h3", "H3"), ("", ""),
           ("bullet", "•"), ("number", "1."), ("todo", "☐"), ("", ""),
           ("quote", "❝"), ("callout", "💡"), ("codeblock", "{ }"), ("table", "⊞"), ("divider", "―"),
           ("image", "🖼")]

_BLOCK_PREFIX = re.compile(r"^(#{1,3}|[-*+]|\d+[.)]|\[[ xX]?\]|[-*] \[[ xX]?\]|>)$")
_INLINE = [(re.compile(r"\*\*([^*\n]+)\*\*$"), "bold"), (re.compile(r"(?<!\*)\*([^*\n]+)\*$"), "italic"),
           (re.compile(r"~~([^~\n]+)~~$"), "strike"), (re.compile(r"`([^`\n]+)`$"), "code")]


def editor_markdown(blocks: list[Block]) -> str:
    """Markdown for loading a note: line breaks inside a paragraph become separate paragraphs."""
    out: list[Block] = []
    for b in blocks:
        text = "".join(r.text for r in b.rich_text)
        if b.type == "paragraph" and "\n" in text and not b.children:
            line: list[RichText] = []
            for run in b.rich_text:
                parts = run.text.split("\n")
                for n, part in enumerate(parts):
                    if n:
                        out.append(Block(type="paragraph", rich_text=line))
                        line = []
                    if part:
                        line.append(RichText(part, run.bold, run.italic, run.strike, run.underline, run.code,
                                             run.href))
            out.append(Block(type="paragraph", rich_text=line))
        else:
            out.append(b)
    return blocks_to_md(out)


class RichNoteEdit(RemoteImagesMixin, QTextEdit):
    """The note text area. ``set_blocks`` loads a note, ``blocks`` reads it back."""

    modified = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAcceptRichText(False)  # pasted HTML would bring formats Notion cannot store; text only
        self.setTabChangesFocus(False)
        self.document().setDocumentMargin(14)
        self.textChanged.connect(self.modified.emit)
        self.format_actions: dict[str, QAction] = {}
        for key, label, shortcut in FORMAT_ACTIONS + BLOCK_ACTIONS:
            if key:
                act = QAction(label, self, triggered=lambda _=False, k=key: self.apply(k))
                if shortcut:
                    act.setShortcut(QKeySequence(shortcut))
                    act.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
                    self.addAction(act)
                self.format_actions[key] = act

    # ------------------------------------------------------------ load / save
    def set_blocks(self, blocks: list[Block]) -> None:
        self.document().setMarkdown(editor_markdown(blocks), MD)
        self.document().setModified(False)

    def set_markdown(self, markdown: str) -> None:
        self.document().setMarkdown(markdown, MD)
        self.document().setModified(False)

    def blocks(self) -> list[Block]:
        return document_blocks(self.document())

    # --------------------------------------------------------------- actions
    def apply(self, key: str, url: str = "") -> None:
        """Apply a toolbar / menu action at the cursor or to the selection."""
        cur = self.textCursor()
        if key in ("bold", "italic", "strike", "code"):
            self._toggle_inline(cur, key)
        elif key == "link":
            self._insert_link(cur, url)
        elif key in ("h1", "h2", "h3", "text"):
            self._set_heading(cur, 0 if key == "text" else int(key[1]))
        elif key in ("bullet", "number", "todo"):
            self._make_list(cur, key)
        elif key in ("quote", "callout"):
            self._make_quote(cur, callout=key == "callout")
        elif key == "codeblock":
            self._make_code(cur)
        elif key == "table":
            cur.insertBlock()
            fmt = QTextTableFormat()
            fmt.setCellPadding(4)
            fmt.setCellSpacing(0)
            fmt.setBorder(1)
            fmt.setHeaderRowCount(1)
            cur.insertTable(3, 2, fmt)
        elif key == "divider":
            self._insert_divider(cur)
        elif key in ("image", "image_link"):
            if not url and key == "image":
                path, _ = QFileDialog.getOpenFileName(self, "Add a picture", "", images.FILE_FILTER)
                if not path:
                    return
                url = QUrl.fromLocalFile(path).toString()
            elif not url:
                url, ok = QInputDialog.getText(self, "Image", "Link to the image (https://…):")
                if not ok or not url.strip():
                    return
            self._insert_image(cur, url.strip())
        self.setTextCursor(cur)
        self.setFocus()

    def _insert_image(self, cur: QTextCursor, url: str) -> None:
        """A picture on its own line (uploaded to Notion when the note is saved, if it is a file)."""
        if cur.block().text().strip():
            cur.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            cur.insertBlock()
        fmt = QTextImageFormat()
        fmt.setName(url)
        cur.insertImage(fmt)
        cur.insertBlock()
        self.setTextCursor(cur)

    # Paste and drag-and-drop: pictures (from the clipboard, or image files) become image blocks.
    def canInsertFromMimeData(self, source) -> bool:  # noqa: N802
        return source.hasImage() or bool(_image_files(source)) or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source) -> None:  # noqa: N802
        files = _image_files(source)
        if files:
            for path in files:
                self._insert_image(self.textCursor(), QUrl.fromLocalFile(path).toString())
            return
        if source.hasImage() and not source.hasText():
            image = source.imageData()
            if isinstance(image, QImage) and not image.isNull():
                path = _pasted_picture_path()
                image.save(str(path), "PNG")
                self._insert_image(self.textCursor(), QUrl.fromLocalFile(str(path)).toString())
                return
        super().insertFromMimeData(source)

    def _toggle_inline(self, cur: QTextCursor, key: str) -> None:
        current = cur.charFormat()
        fmt = QTextCharFormat()
        if key == "bold":
            fmt.setFontWeight(QFont.Weight.Normal if current.fontWeight() > 500 else QFont.Weight.Bold)
        elif key == "italic":
            fmt.setFontItalic(not current.fontItalic())
        elif key == "strike":
            fmt.setFontStrikeOut(not current.fontStrikeOut())
        else:
            fmt.setFontFixedPitch(not current.fontFixedPitch())
            fmt.setFontFamilies(["Consolas", "monospace"] if not current.fontFixedPitch() else [])
        cur.mergeCharFormat(fmt)
        self.mergeCurrentCharFormat(fmt)

    def _insert_link(self, cur: QTextCursor, url: str = "") -> None:
        text = cur.selectedText() or ""
        if not url:
            url, ok = QInputDialog.getText(self, "Link", "Link address (https://…):", text="https://")
            if not ok or not url.strip() or url.strip() == "https://":
                return
        fmt = QTextCharFormat()
        fmt.setAnchor(True)
        fmt.setAnchorHref(url.strip())
        fmt.setForeground(self.palette().link())
        fmt.setFontUnderline(True)
        cur.insertText(text or url.strip(), fmt)
        cur.setCharFormat(QTextCharFormat())

    def _set_heading(self, cur: QTextCursor, level: int) -> None:
        bf = cur.blockFormat()
        bf.setHeadingLevel(level)
        cur.setBlockFormat(bf)
        cf = QTextCharFormat()
        sizes = {1: 1.8, 2: 1.45, 3: 1.2}
        base = self.font().pointSizeF() or 10
        cf.setFontWeight(QFont.Weight.Bold if level else QFont.Weight.Normal)
        cf.setFontPointSize(base * sizes.get(level, 1.0))
        block_cur = QTextCursor(cur.block())
        block_cur.select(QTextCursor.SelectionType.BlockUnderCursor)
        block_cur.mergeCharFormat(cf)
        cur.mergeBlockCharFormat(cf)
        self.mergeCurrentCharFormat(cf)

    def _make_list(self, cur: QTextCursor, key: str) -> None:
        style = QTextListFormat.Style.ListDecimal if key == "number" else QTextListFormat.Style.ListDisc
        if cur.currentList() and cur.currentList().format().style() == style and key != "todo":
            bf = cur.blockFormat()  # same list again: back to normal text
            cur.currentList().remove(cur.block())
            bf.setIndent(0)
            cur.setBlockFormat(bf)
            return
        fmt = QTextListFormat()
        fmt.setStyle(style)
        cur.createList(fmt)
        bf = cur.blockFormat()
        bf.setMarker(QTextBlockFormat.MarkerType.Unchecked if key == "todo" else QTextBlockFormat.MarkerType.NoMarker)
        cur.setBlockFormat(bf)

    def _make_quote(self, cur: QTextCursor, callout: bool = False) -> None:
        bf = cur.blockFormat()
        bf.setProperty(P.BlockQuoteLevel, 1)
        bf.setLeftMargin(16)
        cur.setBlockFormat(bf)
        if callout and not cur.block().text().startswith("💡"):
            start = QTextCursor(cur.block())
            start.insertText("💡 ")

    def _make_code(self, cur: QTextCursor) -> None:
        bf = cur.blockFormat()
        bf.setProperty(P.BlockCodeFence, "`")
        bf.setNonBreakableLines(True)
        cur.setBlockFormat(bf)
        cf = QTextCharFormat()
        cf.setFontFixedPitch(True)
        cf.setFontFamilies(["Consolas", "monospace"])
        block_cur = QTextCursor(cur.block())
        block_cur.select(QTextCursor.SelectionType.BlockUnderCursor)
        block_cur.mergeCharFormat(cf)
        self.mergeCurrentCharFormat(cf)

    def _insert_divider(self, cur: QTextCursor) -> None:
        cur.insertBlock()
        bf = QTextBlockFormat()
        bf.setProperty(P.BlockTrailingHorizontalRulerWidth, 1)
        cur.setBlockFormat(bf)
        cur.insertBlock(QTextBlockFormat())

    # ------------------------------------------------------- Markdown as you type
    def keyPressEvent(self, event) -> None:  # noqa: N802
        key, text = event.key(), event.text()
        cur = self.textCursor()
        before = cur.block().text()[:cur.positionInBlock()]
        if key == Qt.Key.Key_Space and not cur.hasSelection() and _BLOCK_PREFIX.match(before) and \
                cur.blockFormat().headingLevel() == 0 and not cur.blockFormat().hasProperty(P.BlockCodeFence):
            self._expand_prefix(cur, before)
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers():
            if self._on_enter(cur, before):
                return
        super().keyPressEvent(event)
        if text in ("*", "~", "`"):
            self._expand_inline()

    def _expand_prefix(self, cur: QTextCursor, prefix: str) -> None:
        cur.movePosition(QTextCursor.MoveOperation.StartOfBlock, QTextCursor.MoveMode.KeepAnchor)
        cur.removeSelectedText()
        if cur.currentList():  # a list item typed over: it becomes the new kind of item
            cur.currentList().remove(cur.block())
            bf = cur.blockFormat()
            bf.setIndent(0)
            bf.setMarker(QTextBlockFormat.MarkerType.NoMarker)
            cur.setBlockFormat(bf)
        if prefix.startswith("#"):
            self._set_heading(cur, len(prefix))
        elif "[" in prefix:
            self._make_list(cur, "todo")
            if "x" in prefix.lower():
                bf = cur.blockFormat()
                bf.setMarker(QTextBlockFormat.MarkerType.Checked)
                cur.setBlockFormat(bf)
        elif prefix[0].isdigit():
            self._make_list(cur, "number")
        elif prefix == ">":
            self._make_quote(cur)
        else:
            self._make_list(cur, "bullet")
        self.setTextCursor(cur)

    def _on_enter(self, cur: QTextCursor, before: str) -> bool:
        line = cur.block().text()
        if line.strip() == "```" and not cur.blockFormat().hasProperty(P.BlockCodeFence):
            cur.select(QTextCursor.SelectionType.BlockUnderCursor if cur.block().position() else
                       QTextCursor.SelectionType.LineUnderCursor)
            cur.removeSelectedText()
            if cur.block().position():
                cur.insertBlock()
            self._make_code(cur)
            self.setTextCursor(cur)
            return True
        if line.strip() in ("---", "***") and not cur.currentList():
            cur.select(QTextCursor.SelectionType.LineUnderCursor)
            cur.removeSelectedText()
            bf = QTextBlockFormat()
            bf.setProperty(P.BlockTrailingHorizontalRulerWidth, 1)
            cur.setBlockFormat(bf)
            cur.insertBlock(QTextBlockFormat())
            self.setTextCursor(cur)
            return True
        if not line and (cur.currentList() or cur.blockFormat().hasProperty(P.BlockQuoteLevel)):
            if cur.currentList():  # Enter on an empty list item ends the list
                cur.currentList().remove(cur.block())
            bf = QTextBlockFormat()
            cur.setBlockFormat(bf)
            return True
        if cur.blockFormat().headingLevel() and cur.atBlockEnd():
            cur.insertBlock(QTextBlockFormat(), QTextCharFormat())  # after a heading: normal text
            self.setTextCursor(cur)
            self.setCurrentCharFormat(QTextCharFormat())
            return True
        if cur.blockFormat().hasProperty(P.BlockCodeFence) and not line and cur.block().previous().text() == "":
            return False
        return False

    def _expand_inline(self) -> None:
        cur = self.textCursor()
        before = cur.block().text()[:cur.positionInBlock()]
        if cur.blockFormat().hasProperty(P.BlockCodeFence):
            return
        for pattern, key in _INLINE:
            m = pattern.search(before)
            if m:
                inner = m.group(1)
                cur.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor,
                                 len(m.group(0)))
                cur.removeSelectedText()
                fmt = QTextCharFormat()
                if key == "bold":
                    fmt.setFontWeight(QFont.Weight.Bold)
                elif key == "italic":
                    fmt.setFontItalic(True)
                elif key == "strike":
                    fmt.setFontStrikeOut(True)
                else:
                    fmt.setFontFixedPitch(True)
                    fmt.setFontFamilies(["Consolas", "monospace"])
                cur.insertText(inner, fmt)
                cur.setCharFormat(QTextCharFormat())
                self.setTextCursor(cur)
                self.setCurrentCharFormat(QTextCharFormat())
                return

    # ------------------------------------------------------------- right click
    def contextMenuEvent(self, event) -> None:  # noqa: N802
        menu = self.createStandardContextMenu(event.pos())
        if not self.isReadOnly():
            menu.addSeparator()
            fmt_menu = menu.addMenu("Format")
            for key, label, _ in FORMAT_ACTIONS:
                fmt_menu.addAction(self.format_actions[key])
            insert = menu.addMenu("Insert")
            for key, label, _ in BLOCK_ACTIONS:
                insert.addSeparator() if not key else insert.addAction(self.format_actions[key])
        menu.exec(event.globalPos())
        menu.deleteLater()


# ------------------------------------------------------------------ document -> blocks
def _runs(block) -> list[RichText]:
    runs: list[RichText] = []
    it = block.begin()
    while not it.atEnd():
        frag = it.fragment()
        cf = frag.charFormat()
        if frag.isValid() and not cf.isImageFormat():
            text = frag.text().replace(LINE_SEPARATOR, "\n")
            run = RichText(text, bold=cf.fontWeight() > 500, italic=cf.fontItalic(), strike=cf.fontStrikeOut(),
                           underline=cf.fontUnderline() and not cf.isAnchor(), code=cf.fontFixedPitch(),
                           href=cf.anchorHref() or None)
            if runs and (runs[-1].bold, runs[-1].italic, runs[-1].strike, runs[-1].underline, runs[-1].code,
                         runs[-1].href) == (run.bold, run.italic, run.strike, run.underline, run.code, run.href):
                runs[-1].text += run.text
            else:
                runs.append(run)
        it += 1
    return runs


def _cell_runs(cell) -> list[RichText]:
    """A table cell's text (a cell can hold several paragraphs; Qt sometimes adds an empty one)."""
    runs: list[RichText] = []
    block = cell.firstCursorPosition().block()
    last = cell.lastCursorPosition().position()
    while block.isValid() and block.position() <= last:
        part = _runs(block)
        if part:
            if runs:
                runs.append(RichText("\n"))
            runs += part
        block = block.next()
    return runs


def _image_files(mime) -> list[str]:
    """Image files among dropped or pasted files."""
    if not mime.hasUrls():
        return []
    return [u.toLocalFile() for u in mime.urls()
            if u.isLocalFile() and Path(u.toLocalFile()).suffix.lower() in images.UPLOAD_TYPES]


def _pasted_picture_path() -> Path:
    """Where a picture pasted from the clipboard is kept until the note is saved."""
    import tempfile
    import time
    folder = Path(tempfile.gettempdir()) / "NotionNotesReader" / "pasted"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"Pasted picture {time.strftime('%Y-%m-%d %H-%M-%S')}.png"


def _images(block) -> list[Block]:
    out = []
    it = block.begin()
    while not it.atEnd():
        cf = it.fragment().charFormat()
        if cf.isImageFormat():
            out.append(Block(type="image", url=cf.toImageFormat().name()))
        it += 1
    return out


def document_blocks(doc: QTextDocument) -> list[Block]:
    """The editor's document as the app's Block model (what is written to Notion)."""
    out: list[Block] = []
    list_stack: list[tuple[int, Block]] = []  # (indent, item) of the list being built
    done_tables = set()
    code: Optional[Block] = None
    block = doc.begin()
    while block.isValid():
        cursor = QTextCursor(block)
        table = cursor.currentTable()
        if table is not None:
            key = table.firstPosition()
            if key not in done_tables:
                done_tables.add(key)
                rows = [[_cell_runs(table.cellAt(r, c)) for c in range(table.columns())]
                        for r in range(table.rows())]
                # Qt's Markdown import shows the header row in bold but does not mark it as a header.
                header = table.format().headerRowCount() > 0 or (table.rows() > 1 and all(
                    table.cellAt(0, c).format().fontWeight() > 500 or all(run.bold for run in rows[0][c])
                    for c in range(table.columns()) if rows[0][c]))
                if header and rows:
                    for cell in rows[0]:
                        for run in cell:
                            run.bold = False
                out.append(Block(type="table", rows=rows, has_header_row=bool(header)))
                list_stack, code = [], None
            block = block.next()
            continue
        bf = block.blockFormat()
        text = block.text()
        if bf.hasProperty(P.BlockCodeFence):
            lang = bf.property(P.BlockCodeLanguage) or ""
            if code is not None and code.language == lang:
                code.rich_text[0].text += "\n" + text
            else:
                code = Block(type="code", rich_text=[RichText(text)], language=str(lang))
                out.append(code)
            list_stack = []
            block = block.next()
            continue
        code = None
        if bf.hasProperty(P.BlockTrailingHorizontalRulerWidth):
            out.append(Block(type="divider"))
            list_stack = []
            block = block.next()
            continue
        out.extend(_images(block))
        runs = _runs(block)
        tl = block.textList()
        if tl is not None:
            style = tl.format().style()
            marker = bf.marker()
            if marker in (QTextBlockFormat.MarkerType.Checked, QTextBlockFormat.MarkerType.Unchecked):
                item = Block(type="to_do", rich_text=runs, checked=marker == QTextBlockFormat.MarkerType.Checked)
            elif style == QTextListFormat.Style.ListDecimal:
                item = Block(type="numbered_list_item", rich_text=runs)
            else:
                item = Block(type="bulleted_list_item", rich_text=runs)
            indent = tl.format().indent()
            while list_stack and list_stack[-1][0] >= indent:
                list_stack.pop()
            (list_stack[-1][1].children if list_stack else out).append(item)
            list_stack.append((indent, item))
            block = block.next()
            continue
        list_stack = []
        if not text.strip():
            block = block.next()
            continue
        level = bf.headingLevel()
        if level:
            out.append(Block(type=f"heading_{min(level, 3)}", rich_text=runs))
        elif bf.property(P.BlockQuoteLevel):
            if text.startswith("💡"):
                if runs and runs[0].text.startswith("💡"):
                    runs[0].text = runs[0].text[1:].lstrip()
                out.append(Block(type="callout", rich_text=[r for r in runs if r.text], icon="💡"))
            else:
                out.append(Block(type="quote", rich_text=runs))
        else:
            out.append(Block(type="paragraph", rich_text=runs))
        block = block.next()
    return out
