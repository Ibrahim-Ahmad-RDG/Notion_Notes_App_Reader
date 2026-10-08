"""The built-in "Getting started" guide.

The guide is a Markdown file shipped in assets/guide (it also reads well on
GitHub). It is parsed with the app's own Markdown parser and split into
sections at "## " headings, which the guide windows list as a table of contents.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from notion_feed_reader.markdown_text import parse_markdown
from notion_feed_reader.models import Block, plain_text
from notion_feed_reader.resources import ASSETS

GUIDE_DIR = ASSETS / "guide"
GUIDE_FILE = GUIDE_DIR / "GETTING_STARTED.md"


@dataclass
class GuideSection:
    title: str
    blocks: list[Block]


@dataclass
class Guide:
    title: str
    sections: list[GuideSection]  # the first one is the introduction


def _resolve_images(blocks: list[Block]) -> list[Block]:
    """Relative image paths -> absolute files next to the guide."""
    out = []
    for b in blocks:
        if b.type == "image" and b.url and "://" not in b.url:
            b = replace(b, url=str((GUIDE_DIR / b.url).resolve()))
        out.append(replace(b, children=_resolve_images(b.children)))
    return out


def load_guide(path: Path = GUIDE_FILE) -> Guide:
    blocks = _resolve_images(parse_markdown(path.read_text(encoding="utf-8"), soft_breaks=True))
    title = "Getting started"
    if blocks and blocks[0].type == "heading_1":
        title = plain_text(blocks[0].rich_text)
        blocks = blocks[1:]
    sections = [GuideSection("Introduction", [])]
    for b in blocks:
        if b.type == "heading_1" or b.type == "heading_2":
            sections.append(GuideSection(plain_text(b.rich_text), [b]))
        else:
            sections[-1].blocks.append(b)
    return Guide(title, [s for s in sections if s.blocks])


def image_files(guide: Guide) -> list[Path]:
    files: list[Path] = []

    def walk(blocks: list[Block]) -> None:
        for b in blocks:
            if b.type == "image" and b.url and "://" not in b.url:
                files.append(Path(b.url))
            walk(b.children)

    for s in guide.sections:
        walk(s.blocks)
    return files
