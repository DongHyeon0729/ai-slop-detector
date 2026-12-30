"""Sentences, words and morphemes, always with positions in the unit they came from."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from kiwipiepy import Kiwi

from .document import Document, Span, Unit

HANGUL = re.compile(r"[가-힣]")
WORD = re.compile(r"\S*[^\W_]\S*")


@lru_cache(maxsize=1)
def _kiwi() -> Kiwi:
    return Kiwi()


@dataclass(frozen=True)
class Morph:
    form: str
    tag: str  # Sejong tag, for example NNG, VV, EC; English words are SL
    start: int
    end: int


@lru_cache(maxsize=20000)
def morphs(text: str) -> tuple[Morph, ...]:
    return tuple(Morph(t.form, t.tag.split("-")[0], t.start, t.start + t.len) for t in _kiwi().tokenize(text))


def words(text: str) -> int:
    return len(WORD.findall(text))


def is_korean(text: str) -> bool:
    hangul = len(HANGUL.findall(text))
    latin = len(re.findall(r"[A-Za-z]", text))
    return hangul * 2 > latin


_ENGLISH_END = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=[\"'(\[]?[A-Z0-9])")
_ABBREVIATION = re.compile(r"(?:\b(?:Mr|Mrs|Ms|Dr|Prof|St|vs|etc|Fig|Eq|No|al|e\.g|i\.e|U\.S|Jr|Sr|Inc|Co)|\b[A-Z])\.$")


@lru_cache(maxsize=20000)
def _cuts(text: str) -> tuple[tuple[int, int], ...]:
    """(start, end) of each sentence, without surrounding spaces."""
    out = []
    for line in re.finditer(r"[^\n]+", text):
        if HANGUL.search(line[0]):
            pieces = [(s.start, s.end) for s in _kiwi().split_into_sents(line[0])]
        else:
            pieces, begin = [], 0
            for m in _ENGLISH_END.finditer(line[0]):
                if not _ABBREVIATION.search(line[0][begin : m.start()]):
                    pieces.append((begin, m.start()))
                    begin = m.end()
            pieces.append((begin, len(line[0])))
        for a, b in pieces:
            piece = line[0][a:b]
            left = len(piece) - len(piece.lstrip())
            if piece.strip():
                out.append((line.start() + a + left, line.start() + a + len(piece.rstrip())))
    return tuple(out)


def sentences(unit: Unit) -> list[Span]:
    return [Span(unit, a, b) for a, b in _cuts(unit.text)]


def sentence_at(unit: Unit, start: int, end: int) -> Span:
    """The sentence that holds the given characters, widened when they cross a boundary."""
    hit = [(a, b) for a, b in _cuts(unit.text) if a < end and b > start]
    return Span(unit, min(a for a, _ in hit), max(b for _, b in hit)) if hit else Span(unit, start, end)


def document_words(document: Document) -> int:
    return sum(words(u.text) for u in document.judged)
