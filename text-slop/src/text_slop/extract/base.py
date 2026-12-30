"""What every reader shares: the raw unit, text cleaning and the roles that depend on the whole document."""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field

from text_slop.document import Document, Role, Unit


class Unreadable(Exception):
    """The file cannot be read. The message is Korean and tells the user what to do."""


@dataclass
class Draft:
    """A unit before numbering. `spot` is its position on the page, used to find running headers."""

    text: str
    role: Role
    page: int | None
    where: str
    group: str
    spot: tuple[int, int] | None = None


@dataclass
class Result:
    drafts: list[Draft]
    page_word: str = ""
    warnings: list[str] = field(default_factory=list)


MONO = re.compile(
    r"consolas|menlo|courier|d2coding|jetbrains ?mono|monaco|source ?code|fira ?code|\bmono\b|mono$", re.IGNORECASE
)

_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"))
_SPACES = re.compile(r"[^\S\n]+")
_CONTROL = re.compile(r"[\x00-\x08\x0e-\x1f]")
_LEADING_GLYPH = re.compile(r"^[\ue000-\uf8ff]", re.MULTILINE)
REFERENCES = re.compile(r"^[\dⅠ-ⅫIVX. ]{0,6}(참\s?고\s?문\s?헌|references?|bibliography)\s*$", re.IGNORECASE)
_APPENDIX = re.compile(r"^[\dⅠ-ⅫIVXA-Z. ]{0,6}(부\s?록|appendix|저자\s?소개|biography)", re.IGNORECASE)
_ENTRY = re.compile(
    r"\b(?:19|20)\d\d(?!\d|년)|^\[\d+\]|https?://|\bdoi\b|et al|\bvol\.|\bpp\.|[『「]", re.IGNORECASE | re.MULTILINE
)
_PAGE_NUMBER = re.compile(r"^[-–—\s]*(\d{1,4}|[ivx]{1,5})(\s*(/|of)\s*\d{1,4})?[-–—\s]*(쪽|페이지)?$", re.IGNORECASE)


def clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(_INVISIBLE)
    text = _CONTROL.sub("", text.replace("\r\n", "\n").replace("\r", "\n").replace("\v", "\n"))
    text = _LEADING_GLYPH.sub("•", text.strip())
    lines = (_SPACES.sub(" ", line).strip() for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


def reading_rows[T](items: list[T], box: Callable[[T], tuple[float, float, float, float]]) -> list[T]:
    """Visual reading order for free-standing boxes (x0, y0, x1, y1): rows from the top, left to right."""
    rows: list[list[T]] = []
    limit = 0.0
    for item in sorted(items, key=lambda i: (box(i)[1], box(i)[0])):
        _, top, _, bottom = box(item)
        if rows and top < limit:
            rows[-1].append(item)
            limit = min(limit, top + (bottom - top) / 2)
        else:
            rows.append([item])
            limit = top + (bottom - top) / 2
    return [item for row in rows for item in sorted(row, key=lambda i: box(i)[0])]


def _mark_furniture(drafts: list[Draft]) -> None:
    pages = {d.page for d in drafts if d.page is not None}
    seen: defaultdict[tuple, set[int]] = defaultdict(set)

    def key(d: Draft) -> tuple:
        return (re.sub(r"\d+", "0", d.text), d.spot)

    for d in drafts:
        if d.spot is not None and d.page is not None:
            seen[key(d)].add(d.page)
    for d in drafts:
        if d.spot is None or d.role is Role.TITLE:
            continue
        count = len(seen[key(d)])
        if count >= 3 and count * 4 >= len(pages):
            d.role = Role.FURNITURE


def _mark_references(drafts: list[Draft]) -> None:
    """A bibliography starts at its heading and lasts as long as each new heading is followed by entries."""
    text = [d for d in drafts if d.role not in (Role.FURNITURE, Role.NOTE)]
    inside = False
    for i, d in enumerate(text):
        short = len(d.text) < 30
        starts = short and d.role is not Role.CELL and REFERENCES.match(d.text)
        if starts or (inside and d.role in (Role.HEADING, Role.TITLE)):
            # A table of contents names the bibliography too, but no entries follow there.
            after = [a for a in text[i + 1 : i + 5] if a.role not in (Role.HEADING, Role.TITLE)]
            entries = sum(bool(_ENTRY.search(a.text)) for a in after)
            inside = bool(after) and entries * 2 >= len(after) and not (short and _APPENDIX.match(d.text))
            if starts and inside:
                d.role = Role.HEADING
        elif inside:
            d.role = Role.REFERENCE


def build(name: str, result: Result) -> Document:
    drafts = []
    for d in result.drafts:
        d.text = clean(d.text)
        if not d.text:
            continue
        at_edge = d.spot is not None and not 4 < d.spot[1] < 45
        if at_edge and _PAGE_NUMBER.match(d.text) and d.role not in (Role.TITLE, Role.CELL):
            d.role = Role.FURNITURE
        drafts.append(d)
    _mark_furniture(drafts)
    _mark_references(drafts)
    units = tuple(Unit(i, d.text, d.role, d.page, d.where, d.group) for i, d in enumerate(drafts))
    return Document(name, result.page_word, units, tuple(result.warnings))
