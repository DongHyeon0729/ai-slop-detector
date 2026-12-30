"""PDF lines. Korean PDFs often store no spaces, so words are told apart by where the glyphs sit."""

from __future__ import annotations

import itertools
import re
import statistics
from collections import Counter
from dataclasses import dataclass

from text_slop.extract.base import MONO

SYMBOL_BULLETS = "•■□▪▫◦●○◆◇▶▷►※★☆✓✔❖➢❍∙"
_PRIVATE = re.compile(r"[\ue000-\uf8ff]+(\s*[\ue000-\uf8ff]+)*")
_WIDE = re.compile(r"[가-힣ㄱ-ㆎ一-鿿]")
_WORD_GAP = 0.15  # in em, above the usual gap between two letters of one word
_PITCH = 0.92


@dataclass
class Char:
    c: str
    x0: float
    x1: float
    y0: float
    y1: float
    base: float
    size: float
    font: str
    bold: bool
    hidden: bool  # invisible text layer: its glyph widths do not match what is drawn


@dataclass
class Line:
    text: str
    x0: float
    x1: float
    y0: float
    y1: float
    base: float
    size: float
    font: str
    bold: bool
    spaced_end: bool = False  # the file stored a space at the end of the line

    @property
    def mono(self) -> bool:
        return bool(MONO.search(self.font))


def page_runs(page) -> list[list[Char]]:
    """The text runs of a page, each split where a gap is too wide to be inside one line.

    A page whose text stands on its side is turned upright first.
    """
    if page.rotation:
        page.remove_rotation()
    runs = []
    sideways: Counter[int] = Counter()
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            if abs(line["dir"][1]) > 0.1:
                sideways[90 if line["dir"][1] < 0 else 270] += sum(len(span["chars"]) for span in line["spans"])
                continue
            run: list[Char] = []
            for span in line["spans"]:
                bold = bool(span["flags"] & 16) or "Bold" in span["font"]
                hidden = span.get("alpha", 255) == 0
                for char in span["chars"]:
                    x0, y0, x1, y1 = char["bbox"]
                    item = Char(char["c"], x0, x1, y0, y1, char["origin"][1], span["size"], span["font"], bold, hidden)
                    if run and item.c.strip() and item.x0 - run[-1].x1 > 1.6 * item.size:
                        runs.append(run)
                        run = []
                    run.append(item)
            if any(c.c.strip() for c in run):
                runs.append(run)
    turn, letters = sideways.most_common(1)[0] if sideways else (0, 0)
    # Labels in a figure may stand on their side too; the whole page does only when hardly anything else is there.
    if letters > 3 * (sum(map(len, runs)) + sideways[360 - turn]):
        page.set_rotation(turn)
        return page_runs(page)
    return runs


def hidden_pitch(pages: list[list[list[Char]]]) -> float:
    """The real advance of a Hangul glyph in em: where punctuation follows a run, nothing lies between."""
    ratios = []
    for runs in pages:
        for first, second in itertools.pairwise(runs):
            a, b = first[0], second[0]
            if a.hidden and b.c in ".,)" and abs(a.base - b.base) < 1 and all(_WIDE.match(c.c) for c in first):
                ratio = (b.x0 - a.x0) / (len(first) * a.size)
                if 0.8 < ratio < 1.02:
                    ratios.append(ratio)
    return statistics.median(ratios) if len(ratios) >= 3 else _PITCH


def narrow(runs: list[list[Char]], pitch: float) -> None:
    """Put the glyphs of an invisible run where they are drawn. Only the start of a run can be trusted."""
    for run in runs:
        x = end = None
        for char in run:
            if not char.hidden:
                continue
            start = x if end is not None and abs(char.x0 - end) < 0.05 * char.size else char.x0
            end = char.x1
            width = pitch * char.size if _WIDE.match(char.c) else char.x1 - char.x0
            char.x0, char.x1 = start, start + width
            x = char.x1


def make_line(chars: list[Char]) -> Line:
    visible = [c for c in chars if c.c.strip()]
    gaps = [(b.x0 - a.x1) / b.size for a, b in itertools.pairwise(chars) if _WIDE.match(a.c) and _WIDE.match(b.c)]
    # Condensed and justified text moves every letter, so the usual gap is the line's own.
    usual = min(sorted(gaps)[len(gaps) // 5], 0.05) if len(gaps) >= 4 else 0.0
    parts = [chars[0].c]
    for a, b in itertools.pairwise(chars):
        # Invisible layers leave a little air between a Latin word and the particle attached to it.
        needed = 0.22 if a.hidden and a.c.isascii() and _WIDE.match(b.c) else _WORD_GAP
        if a.c.strip() and b.c.strip() and (b.x0 - a.x1) / max(a.size, b.size) - usual > needed:
            parts.append(" ")
        parts.append(b.c)
    size = statistics.median(c.size for c in visible)
    main = [c for c in visible if c.size >= size * 0.9] or visible
    fonts = [c.font for c in main]
    return Line(
        text=_symbols("".join(parts).strip()),
        x0=visible[0].x0,
        x1=max(c.x1 for c in visible),
        y0=min(c.y0 for c in main),
        y1=max(c.y1 for c in main),
        base=statistics.median(c.base for c in main),
        size=size,
        font=max(set(fonts), key=fonts.count),
        bold=sum(c.bold for c in main) * 2 > len(main),
        spaced_end=not chars[-1].c.strip(),
    )


def _symbols(text: str) -> str:
    """Private-use glyphs are bullets at the start of a line and unreadable equation symbols elsewhere."""
    lead = re.match(r"[\uf000-\uf0ff](?=\s|[가-힣A-Za-z])", text)
    if lead:
        text = "• " + text[1:].lstrip()
    return _PRIVATE.sub("□", text)
