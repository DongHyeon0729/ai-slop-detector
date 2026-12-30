"""One place, or several places that belong together, where the text is slop."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace

from .document import Span
from .kinds import KINDS, Kind


@dataclass(frozen=True)
class Finding:
    kind_id: str
    spans: tuple[Span, ...]  # in reading order, never empty
    reason: str  # Korean, why this is slop; no advice
    source: str  # "rule", "count" or "reader"
    grade: int = 1  # 1 a careful reader may let it pass, 2 a reviewer would mark it, 3 nobody could defend it
    also: tuple[str, ...] = ()  # other kinds that fit the same place

    def __post_init__(self) -> None:
        if not self.spans:
            raise ValueError("a finding needs a place")

    @property
    def sure(self) -> bool:
        return self.grade >= 2

    @property
    def kind(self) -> Kind:
        return KINDS[self.kind_id]

    @property
    def first(self) -> Span:
        return self.spans[0]

    def with_(self, **changes) -> Finding:
        return replace(self, **changes)


def in_order(spans: Iterable[Span]) -> tuple[Span, ...]:
    """Reading order. Spans of one unit that touch the same characters become one."""
    out: list[Span] = []
    for s in sorted(spans, key=lambda s: (s.unit.index, s.start, -s.end)):
        if out and overlap(out[-1], s):
            out[-1] = Span(s.unit, out[-1].start, max(out[-1].end, s.end))
        else:
            out.append(s)
    return tuple(out)


def overlap(a: Span, b: Span) -> bool:
    return a.unit.index == b.unit.index and a.start < b.end and b.start < a.end
