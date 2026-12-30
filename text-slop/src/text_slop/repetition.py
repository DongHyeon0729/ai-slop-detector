"""The same thing said again and again: phrases and sentences that come back across a document."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

from .document import Document, Role, Span
from .language import morphs, sentences

NOUNS = {"NNG", "NNP", "NR", "SL", "SH", "SN", "XR"}
VERBS = {"VV", "VA"}
# Verbs that carry no content of their own; two texts that share only these say nothing in common.
LIGHT = {
    "하",
    "되",
    "있",
    "없",
    "이",
    "아니",
    "않",
    "위하",
    "대하",
    "통하",
    "따르",
    "의하",
    "관하",
    "같",
    "보",
    "주",
    "지",
}
FUNCTION_WORDS = set(
    "a an the of to in on for and or but with by from as at is are was were be been it its this that these those we "  # noqa: SIM905
    "our their they you your i he she his her not no can will would could should has have had do does did than then "
    "which who what when where how all more most also into over about such if so up out".split()
)


@dataclass(frozen=True)
class Token:
    key: str
    start: int
    end: int
    predicate: bool
    glued: bool  # nothing but a space separates it from the token before: the pair reads as one term


def tokens(text: str) -> list[Token]:
    """Content words in order. Endings and particles are dropped so that inflection does not hide a repeat."""
    out: list[Token] = []
    broken = True  # a particle, ending or mark stood between this content word and the last one
    for m in morphs(text):
        form = m.form.lower()
        if m.tag in ("XSV", "XSA") and out and not broken:
            last = out[-1]
            out[-1] = Token(last.key, last.start, m.end, True, last.glued)
            broken = True
        elif m.tag in VERBS and form not in LIGHT:
            out.append(Token(form, m.start, m.end, True, False))
            broken = True
        elif m.tag in NOUNS and form not in FUNCTION_WORDS:
            out.append(Token(form, m.start, m.end, False, not broken))
            broken = False
        elif m.tag == "XSN" and out and not broken:
            last = out[-1]
            out[-1] = Token(last.key + form, last.start, m.end, last.predicate, last.glued)
        else:
            broken = True
    return out


@dataclass(frozen=True)
class Repeat:
    spans: tuple[Span, ...]
    words: tuple[str, ...]


def _is_term(part: list[Token]) -> bool:
    """A compound noun such as '키 교환 알고리즘' has to come back; it is a name, not a repeated statement."""
    return all(t.glued for t in part[1:]) and not any(t.predicate for t in part)


def repeated_phrases(document: Document, least: int = 3, size: int = 3) -> list[Repeat]:
    """Longest word sequences that occur in at least `least` separate units."""
    lines = [(u, tokens(u.text)) for u in document.judged if u.role is not Role.TITLE]
    where: dict[tuple[str, ...], list[tuple[int, int]]] = defaultdict(list)
    for n, (_, ts) in enumerate(lines):
        for i in range(len(ts) - size + 1):
            where[tuple(t.key for t in ts[i : i + size])].append((n, i))
    found: dict[tuple[str, ...], list[tuple[int, int]]] = {}
    frontier = {k: v for k, v in where.items() if len({n for n, _ in v}) >= least}
    while frontier:
        longer: dict[tuple[str, ...], list[tuple[int, int]]] = defaultdict(list)
        for key, places in frontier.items():
            for n, i in places:
                ts = lines[n][1]
                if i + len(key) < len(ts):
                    longer[(*key, ts[i + len(key)].key)].append((n, i))
        longer = {k: v for k, v in longer.items() if len({n for n, _ in v}) >= least}
        covered = defaultdict(set)
        for key, places in longer.items():
            covered[key[:-1]].update(places)
            covered[key[1:]].update((n, i + 1) for n, i in places)
        for key, places in frontier.items():
            if len({n for n, _ in places}) > len({n for n, _ in covered[key]}):
                found[key] = places
        frontier = longer
    out = []
    for key, places in found.items():
        first = lines[places[0][0]][1][places[0][1] : places[0][1] + len(key)]
        if _is_term(first) or len(set(key)) < size:
            continue
        spans = {}
        for n, i in places:
            unit, ts = lines[n]
            spans.setdefault(unit.index, Span(unit, ts[i].start, _word_end(unit.text, ts[i + len(key) - 1].end)))
        out.append(Repeat(tuple(spans.values()), key))
    return _without_overlap(out)


def _word_end(text: str, end: int) -> int:
    return end + len(re.match(r"[^\s,.;:!?()\[\]\"'“”‘’]*", text[end:])[0])


def _without_overlap(repeats: list[Repeat]) -> list[Repeat]:
    """Keep one phrase per set of places: the most frequent first, then the longest."""
    kept: list[Repeat] = []
    for r in sorted(repeats, key=lambda r: (-len(r.spans), -len(r.words))):
        mine = {(s.unit.index, c) for s in r.spans for c in (s.start, s.end)}
        if not any(_mostly_inside(r, k) for k in kept) and mine:
            kept.append(r)
    return kept


def _mostly_inside(a: Repeat, b: Repeat) -> bool:
    hits = sum(any(s.unit is t.unit and s.start < t.end and t.start < s.end for t in b.spans) for s in a.spans)
    return hits * 2 >= len(a.spans)


def similar_sentences(document: Document, least_words: int = 5, share: float = 0.8) -> list[Repeat]:
    """Groups of sentences that share at least `share` of the content words of the shorter one."""
    items = [
        (s, frozenset(t.key for t in tokens(s.quote)))
        for u in document.judged
        if u.role is not Role.TITLE
        for s in sentences(u)
    ]
    items = [(s, w) for s, w in items if len(w) >= least_words]
    holders: dict[str, list[int]] = defaultdict(list)
    for i, (_, w) in enumerate(items):
        for x in w:
            holders[x].append(i)
    parent = list(range(len(items)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, (_, w) in enumerate(items):
        shared: dict[int, int] = defaultdict(int)
        for x in w:
            for j in holders[x]:
                if j < i:
                    shared[j] += 1
        for j, n in shared.items():
            other = items[j][1]
            if n >= share * min(len(w), len(other)) and min(len(w), len(other)) * 2 >= max(len(w), len(other)):
                parent[root(i)] = root(j)
    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(len(items)):
        groups[root(i)].append(i)
    return [
        Repeat(tuple(items[i][0] for i in g), tuple(sorted(frozenset.intersection(*(items[i][1] for i in g)))))
        for g in groups.values()
        if len(g) >= 2
    ]
