"""Shared by the word processor formats, which have paragraphs and headings but no pages."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from text_slop.document import Role
from text_slop.extract.base import REFERENCES, Draft, clean

_NUMBERED = re.compile(r"^(\d{1,2}\.|\d{1,2}(\.\d{1,2})+\.?|[Ⅰ-Ⅻ]\.)\s+[가-힣A-Z]")


@dataclass
class Flow:
    """Collects paragraphs in body order and names each place by the nearest heading."""

    drafts: list[Draft] = field(default_factory=list)
    heading: str = ""
    count: int = 0
    tables: int = 0

    def _place(self, rest: str) -> str:
        return f"'{self.heading}' 절 {rest}" if self.heading else rest

    def paragraph(self, text: str, role: Role = Role.BODY, group: str | None = None) -> None:
        shown = clean(text)
        if not shown:
            return
        # Converted documents often keep headings in styles that do not say so.
        unmarked = len(shown) <= 40 and not shown.endswith((".", "다", ")")) and _NUMBERED.match(shown)
        if role is Role.BODY and (unmarked or REFERENCES.match(shown)):
            role = Role.HEADING
        if role in (Role.HEADING, Role.TITLE):
            first = shown.split("\n")[0]
            self.heading = first if len(first) <= 30 else first[:30] + "…"
            self.count = 0
            where = f"'{self.heading}' 제목"
        else:
            self.count += 1
            where = self._place(f"{self.count}번째 문단")
        self.drafts.append(Draft(text, role, None, where, group or f"p{len(self.drafts)}"))

    def table(self) -> int:
        self.tables += 1
        return self.tables

    def cell(self, text: str, table: int, row: int, column: int, role: Role = Role.CELL) -> None:
        where = self._place(f"표 {table}, {row}행 {column}열")
        self.drafts.append(Draft(text, role, None, where, f"t{table}"))

    def aside(self, text: str, kind: str, role: Role) -> None:
        """A footnote or text box, placed after the paragraph that holds it."""
        where = self._place(f"{self.count}번째 문단의 {kind}" if self.count else kind)
        self.drafts.append(Draft(text, role, None, where, f"a{len(self.drafts)}"))
