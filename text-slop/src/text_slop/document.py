"""The shape every part of the tool shares: a document is a list of located text units."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum


class Role(StrEnum):
    TITLE = "title"  # title of a slide or of the whole document
    HEADING = "heading"  # heading inside the text
    BODY = "body"  # a paragraph or one bullet
    CELL = "cell"  # one table cell
    NOTE = "note"  # speaker note, footnote
    CODE = "code"  # code, commands, terminal output
    REFERENCE = "reference"  # entry of a bibliography
    FURNITURE = "furniture"  # running header, footer, page number

    @property
    def judged(self) -> bool:
        """Code, bibliographies and running headers are never reported."""
        return self not in (Role.CODE, Role.REFERENCE, Role.FURNITURE)


@dataclass(frozen=True)
class Unit:
    """One piece of text that a person reads as one block."""

    index: int
    text: str
    role: Role
    page: int | None  # slide or page number, None when the format has no pages
    where: str  # Korean place inside the page, for example "표 3행 2열"
    group: str  # units of one text box, table or list share it


@dataclass(frozen=True)
class Document:
    name: str
    page_word: str  # "슬라이드", "쪽", or "" when there are no pages
    units: tuple[Unit, ...]
    warnings: tuple[str, ...] = ()  # Korean, what could not be read

    def page_name(self, page: int) -> str:
        """The way a Korean reader says it: 슬라이드 3, but 3쪽."""
        return f"{page}쪽" if self.page_word == "쪽" else f"{self.page_word} {page}"

    def place(self, unit: Unit) -> str:
        page = self.page_name(unit.page) if unit.page is not None else ""
        return ", ".join(part for part in (page, unit.where) if part)

    @property
    def judged(self) -> list[Unit]:
        return [u for u in self.units if u.role.judged]


@dataclass(frozen=True)
class Span:
    """Exact characters of one unit. The quote is always cut from the document, never typed."""

    unit: Unit
    start: int
    end: int

    def __post_init__(self) -> None:
        if not 0 <= self.start < self.end <= len(self.unit.text):
            raise ValueError(f"span {self.start}:{self.end} is outside unit {self.unit.index}")

    @property
    def quote(self) -> str:
        return self.unit.text[self.start : self.end]


def whole(unit: Unit) -> Span:
    return Span(unit, 0, len(unit.text))


_LOOSE = re.compile(r"[\s\u200b]+")
_QUOTES = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "`": "'"})


def locate(unit: Unit, quote: str) -> Span | None:
    """Find a quote in a unit. Whitespace and quotation marks may differ, nothing else may."""
    start = unit.text.find(quote)
    if quote and start >= 0:
        return Span(unit, start, start + len(quote))
    kept = [i for i, c in enumerate(unit.text) if not _LOOSE.fullmatch(c)]
    squeezed = "".join(unit.text[i] for i in kept).translate(_QUOTES)
    wanted = _LOOSE.sub("", quote).translate(_QUOTES)
    start = squeezed.find(wanted)
    if not wanted or start < 0:
        return None
    return Span(unit, kept[start], kept[start + len(wanted) - 1] + 1)
