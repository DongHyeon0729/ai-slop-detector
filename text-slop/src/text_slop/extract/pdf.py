"""PDF: rebuild paragraphs, columns and tables from positioned text."""

from __future__ import annotations

import io
import itertools
import re
from collections import Counter
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import pymupdf

from text_slop.document import Role
from text_slop.extract.base import Draft, Result, Unreadable
from text_slop.extract.layout import arrange, card_label, holds
from text_slop.extract.pdf_text import SYMBOL_BULLETS, Char, Line, hidden_pitch, make_line, narrow, page_runs

_BULLET = re.compile(rf"^([{SYMBOL_BULLETS}]|[-–—·]\s)")
_NUMBERED = re.compile(r"^(\d{1,2}[.)]\s|\(\d{1,2}\)|\[\d{1,3}\]\s|[가-하][.)]\s|[①-⑳]|[Ⅰ-Ⅻ]\.|[IVX]{1,4}\.\s)")
_HEADING = re.compile(r"^([Ⅰ-Ⅻ]\s?\.|[IVX]{1,4}\.\s|\d{1,2}(\.\d{1,2}){0,3}\.?\s|제\s?\d+\s?[장절]|[A-H]\.\s)")
_SENTENCE_END = re.compile(r"[.!?。][\"'”’)\]]*$")
_HANGUL = re.compile(r"[가-힣]")
_PUNCTUATION = ".,;:!?)]}\"'”’…%"
_CAPTION = re.compile(r"^[\[<(]?\s?(그림|표|Fig\.?|Figure|Table)\s?\d", re.IGNORECASE)
_PROCEEDINGS = re.compile(r"학회|학술|발표회|논문[지집]|Proceedings|Conference|Journal", re.IGNORECASE)


@dataclass
class _Table:
    box: tuple[float, float, float, float]
    cells: list[tuple[int, int, list[Line]]]
    number: int = 0

    x0 = property(lambda self: self.box[0])
    y0 = property(lambda self: self.box[1])
    x1 = property(lambda self: self.box[2])
    y1 = property(lambda self: self.box[3])


@dataclass
class _Paragraph:
    lines: list[Line]
    where: str = ""
    role: Role = Role.BODY
    group: str = ""
    text: str = ""
    page: int = 0
    column: str = ""
    full_end: bool = False  # the last line reaches the right margin
    indented: bool = False
    ends: tuple[int, str] = (0, "")
    spot: tuple[int, int] | None = None

    def draft(self) -> Draft:
        return Draft(self.text, self.role, self.page, self.where, self.group, self.spot)


@dataclass
class _Page:
    number: int
    width: float
    height: float
    items: list  # Line and _Table, not yet ordered
    gutter: float | None
    panels: list  # drawn rectangles and pictures that may be cards


def _box(item) -> tuple[float, float, float, float]:
    return item.x0, item.y0, item.x1, item.y1


def _gutter(runs: list[list[Char]], width: float) -> float | None:
    """The x that splits a two-column page: text on both sides of it, almost no line across it."""
    spans = [(run[0].x0, run[-1].x1, round(run[0].base / 3)) for run in runs]
    best: list[int] = []
    least = 0
    for x in range(int(width * 0.4), int(width * 0.6)):
        sides: tuple[dict, dict] = ({}, {})
        for a, b, row in spans:
            if b <= x or a >= x:
                side = sides[a >= x]
                low, high = side.get(row, (a, b))
                side[row] = min(low, a), max(high, b)
        left, right = (sum(high - low > width * 0.2 for low, high in side.values()) for side in sides)
        crossing = len({row for a, b, row in spans if a < x < b})
        if min(left, right) < 5 or crossing > min(left, right) + 4:
            continue
        if not best or crossing < least:
            best, least = [x], crossing
        elif crossing == least:
            best.append(x)
    return best[len(best) // 2] if best else None


def _join_runs(runs: list[list[Char]], gutter: float | None, reach: float = 1.2) -> list[Line]:
    """Runs on one baseline that nearly touch are one line."""
    rows: list[tuple[float, float, list[list[Char]]]] = []
    for run in sorted(runs, key=lambda r: (-r[0].size, r[0].base, r[0].x0)):
        base, size = run[0].base, run[0].size
        for row_base, row_size, row in rows:
            if abs(base - row_base) < (0.35 if size > 0.85 * row_size else 0.6) * row_size:
                row.append(run)
                break
        else:
            rows.append((base, size, [run]))
    lines = []
    for _, _, row in sorted(rows, key=lambda r: r[0]):
        row.sort(key=lambda r: r[0].x0)
        current = list(row[0])
        for run in row[1:]:
            size = max(current[-1].size, run[0].size)
            gap = run[0].x0 - current[-1].x1
            marker = current[0].c in SYMBOL_BULLETS or len(current) == 1 and "가" <= current[0].c <= "힣"
            lone = marker and len(current) <= 2
            split = gutter is not None and current[-1].x1 <= gutter + 3 and run[0].x0 >= gutter - 3 and gap > size
            twin = run[0].c == current[0].c and abs(run[0].x0 - current[0].x0) < 1 and len(run) == len(current)
            if twin:
                continue
            stacked = -gap > 1.5 * size and abs(run[0].base - current[0].base) > 0.15 * size
            if not split and not stacked and gap < (4 if lone else reach) * size:
                current += run
            else:
                lines.append(make_line(current))
                current = list(run)
        lines.append(make_line(current))
    return [line for line in lines if line.text]


def _tables(page) -> list[tuple[tuple, list[tuple[int, int, tuple]]]]:
    if len(page.get_cdrawings()) < 3:
        return []
    found = []
    for table in page.find_tables().tables:
        if table.row_count < 2 or table.col_count < 2:
            continue
        cells = [
            (row, column, box)
            for row, line in enumerate(table.rows, 1)
            for column, box in enumerate(line.cells, 1)
            if box is not None
        ]
        found.append((tuple(table.bbox), cells))
    return found


def _layout(number: int, page, runs: list[list[Char]]) -> _Page:
    width, height = page.rect.width, page.rect.height
    gutter = _gutter(runs, width) if height >= width else None
    tables = _tables(page) if runs else []
    inside: dict[tuple[int, int], list[list[Char]]] = {}
    outside = []
    for run in runs:
        pieces: list[tuple[tuple[int, int] | None, list[Char]]] = []
        for char in run:
            x, y = (char.x0 + char.x1) / 2, char.base - char.size * 0.3
            key = next(
                (
                    (t, c)
                    for t, (_, cells) in enumerate(tables)
                    for c, (_, _, box) in enumerate(cells)
                    if box[0] <= x < box[2] and box[1] <= y < box[3]
                ),
                None,
            )
            if not char.c.strip() and pieces or pieces and pieces[-1][0] == key:
                pieces[-1][1].append(char)
            else:
                pieces.append((key, [char]))
        for key, chars in pieces:
            if any(c.c.strip() for c in chars):
                (outside if key is None else inside.setdefault(key, [])).append(chars)
    items: list = _join_runs(outside, gutter, 3 if gutter else 1.2 if width > height else 2)
    for t, (box, cells) in enumerate(tables):
        filled = [
            (row, col, _join_runs(inside[t, c], None)) for c, (row, col, _) in enumerate(cells) if (t, c) in inside
        ]
        if filled:
            items.append(_Table(box, filled))
    panels = []
    if width > height:
        drawn = [d["rect"] for d in page.get_cdrawings()] + [i["bbox"] for i in page.get_image_info()]
        panels = list({tuple(map(round, r)) for r in drawn if r[2] - r[0] > 40 and r[3] - r[1] > 24})
    return _Page(number, width, height, items, gutter, panels)


def _columns(page: _Page) -> list[tuple[str, list]]:
    """Portrait reading order: full-width items cut the page into bands, read left column then right."""
    items = sorted(page.items, key=lambda i: (i.y0, i.x0))
    if page.gutter is None:
        return [("", items)]
    streams: list[tuple[str, list]] = []
    left: list = []
    right: list = []
    full: list = []

    def flush() -> None:
        streams.extend(s for s in (("왼쪽 단", left[:]), ("오른쪽 단", right[:])) if s[1])
        left.clear()
        right.clear()

    for item in items:
        centred = abs(item.x0 + item.x1 - 2 * page.gutter) < 12
        if centred or item.x0 < page.gutter - 8 and item.x1 > page.gutter + 8:
            if left or right:
                flush()
                full = []
                streams.append(("", full))
            elif not full:
                streams.append(("", full))
            full.append(item)
        else:
            (left if (item.x0 + item.x1) / 2 < page.gutter else right).append(item)
            full = []
    flush()
    return streams


def _blocks(page: _Page) -> tuple[list[tuple[str, list]], dict[str, tuple[str | None, int | None]]]:
    """Slide reading order. Lines stacked closely in one card make a block, and blocks are arranged by layout."""
    lines = sorted((i for i in page.items if isinstance(i, Line)), key=lambda i: (i.base, i.x0))
    # A rectangle behind a single line is a highlight, not a card.
    frames = sorted(
        (p for p in page.panels if sum(holds(p, _box(line)) for line in lines) >= 2),
        key=lambda p: (p[2] - p[0]) * (p[3] - p[1]),
    )
    blocks: list[list[Line]] = []
    homes: list[tuple | None] = []
    for line in lines:
        home = next((p for p in frames if holds(p, _box(line))), None)
        for block, other in zip(blocks, homes, strict=True):
            last = block[-1]
            if (
                home == other
                and 0 < line.base - last.base <= 2.1 * line.size
                and min(line.x1, last.x1) - max(line.x0, last.x0) > -line.size
                and abs(line.size - last.size) <= 0.1 * line.size
                and (
                    abs(line.x0 - last.x0) < 4 * line.size or abs(line.x0 + line.x1 - last.x0 - last.x1) < 3 * line.size
                )
            ):
                block.append(line)
                break
        else:
            blocks.append([line])
            homes.append(home)
    entries: list[list] = blocks + [[t] for t in page.items if isinstance(t, _Table)]
    boxes = [(min(i.x0 for i in e), min(i.y0 for i in e), max(i.x1 for i in e), max(i.y1 for i in e)) for e in entries]
    streams, marks = [], {}
    for position, place in enumerate(arrange(boxes, page.panels, page.width, page.height)):
        streams.append((str(position), entries[place.index]))
        marks[str(position)] = (place.group, place.card)
    return streams, marks


class _Text:
    """Joins wrapped lines. Where the file kept no space, the words of the document and Kiwi decide."""

    def __init__(self, lines: list[Line]) -> None:
        self.words = Counter(w.strip(_PUNCTUATION + "([{\"'“‘") for line in lines for w in line.text.split()[1:-1])
        self.keeps_spaces = bool(lines) and sum(line.spaced_end for line in lines) > 0.25 * len(lines)

    def join(self, head: str, line: Line, spaced_end: bool, tail: str = "") -> str:
        tail = tail or line.text
        if spaced_end:
            return f"{head} {tail}"
        if head.endswith("-"):
            wrapped = re.search(r"[A-Za-z]-$", head) and tail[:1].islower()
            return head[:-1] + tail if wrapped and not self._hyphenated(head, tail) else head + tail
        a, b = head[-1], tail[:1]
        if not (_HANGUL.match(a) or _HANGUL.match(b)) or a in ",;:" or (a in ".!?" and not b.isdigit()):
            return f"{head} {tail}"
        if self.keeps_spaces or (_HANGUL.match(a) and b == "("):
            return head + tail
        return head + tail if self._one_word(head, tail) else f"{head} {tail}"

    def _hyphenated(self, head: str, tail: str) -> bool:
        """The hyphen belongs to the word (well-known) and was not put in to break the line (docu-ment)."""
        first = head.split()[-1].strip(_PUNCTUATION + "([{\"'“‘")[:-1]
        second = tail.split()[0].strip(_PUNCTUATION)
        if "-" in first or self.words[f"{first}-{second}"]:
            return True
        if self.words[first + second]:
            return False
        # Short parts such as "an-other" or "on-line" are words by chance. AI-generated is not.
        long = (len(first) > 2 or first.isupper()) and len(second) > 2
        return first.lower() in ("well", "self") or bool(long and self.words[first] and self.words[second])

    def _one_word(self, head: str, tail: str) -> bool:
        last, first = head.split()[-1], tail.split()[0]
        whole = (last + first).strip(_PUNCTUATION + "([{\"'“‘")
        if self.words[whole]:
            return True
        if self.words[last] > 1 and self.words[first.strip(_PUNCTUATION)] > 1:
            return False
        before = head.split()[-3:]
        after = tail.split()[:3]
        sample = " ".join([*before[:-1], before[-1] + after[0], *after[1:]])
        boundary = len("".join(before))
        spaced = _kiwi().space(sample)
        seen = 0
        for char in spaced:
            if seen == boundary:
                return char != " "
            seen += char != " "
        return True


@cache
def _kiwi():
    from kiwipiepy import Kiwi

    return Kiwi()


def _first_width(line: Line) -> float:
    word = line.text.split()[0]
    return (line.x1 - line.x0) * len(word) / max(len(line.text), 1)


def _starts_new(paragraph: list[Line], line: Line, margin: float, right: float, slide: bool, body_font: str) -> bool:
    previous = paragraph[-1]
    size = line.size
    step = line.base - previous.base
    if not 0.5 * size < step <= 2.1 * size or abs(previous.size - size) > 0.08 * size:
        return True
    if len(paragraph) > 1 and step > (previous.base - paragraph[-2].base) * 1.25 + 1:
        return True
    if _BULLET.match(line.text) or previous.mono != line.mono:
        return True
    full = right - previous.x1 < 1.2 * size
    if _NUMBERED.match(line.text) and (not full or _SENTENCE_END.search(previous.text)):
        return True
    if _HEADING.match(paragraph[0].text) and previous.font != body_font and line.font == body_font:
        return True
    if previous.bold and not line.bold and not _BULLET.match(paragraph[0].text):
        return True
    if _CAPTION.match(paragraph[0].text) and previous.x0 - margin > 1.5 * size and line.x0 - margin < 0.5 * size:
        return True
    centred = abs(previous.x0 + previous.x1 - line.x0 - line.x1) < 1.2 * size and abs(previous.x0 - line.x0) > size
    marked = _BULLET.match(paragraph[0].text) or _NUMBERED.match(paragraph[0].text)
    if centred:
        if size > 1.15 * paragraph[0].size or not slide and line.font != body_font:
            return False
        free = (right - margin) - (previous.x1 - previous.x0)
    else:
        if not marked and line.x0 - margin > 0.7 * size and previous.x0 - margin < 0.3 * size:
            return True
        free = right - previous.x1
    if slide and _SENTENCE_END.search(previous.text):
        return True
    return free > _first_width(line) + 0.3 * size


def _paragraphs(streams: list[tuple[str, list]], slide: bool, body_font: str) -> list[tuple[str, object]]:
    """Cut each stream into paragraphs. Tables stay where they are in the order."""
    out: list[tuple[str, object]] = []
    for name, items in streams:
        # Margins belong to lines of one size in one column, wherever a figure or table splits it.
        column = [i for n, others in streams if n == name for i in others if isinstance(i, Line)]
        current: list[Line] = []
        for item in items:
            if isinstance(item, _Table):
                if current:
                    out.append((name, current))
                    current = []
                out.append((name, item))
                continue
            if current:
                margin, right = _margins(column, item)
                if _starts_new(current, item, margin, right, slide, body_font):
                    out.append((name, current))
                    current = []
            current.append(item)
        if current:
            out.append((name, current))
    return out


def _margins(column: list[Line], line: Line) -> tuple[float, float]:
    peers = [
        other
        for other in column
        if abs(other.size - line.size) <= 0.08 * line.size and abs(other.x0 - line.x0) < 3 * line.size
    ]
    starts = Counter(round(other.x0) for other in peers)
    ends = sorted(other.x1 for other in peers)
    return starts.most_common(1)[0][0], ends[int(len(ends) * 0.95)]


def _cell_paragraphs(lines: list[Line], body_font: str) -> list[list[Line]]:
    stacked = sorted(lines, key=lambda i: (i.base, i.x0))
    return [p for _, p in _paragraphs([("", stacked)], False, body_font)]


def _is_picture(page, runs: list[list[Char]]) -> bool:
    """Nothing is typed, or only a page number or a stamp on top of a scan."""
    if not runs:
        return bool(page.get_images() or page.get_cdrawings())
    if sum(map(len, runs)) > 20:
        return False
    drawn = max((abs(pymupdf.Rect(i["bbox"]) & page.rect) for i in page.get_image_info()), default=0)
    return drawn > 0.7 * abs(page.rect)


def _ocr(page) -> list[Line] | None:
    try:
        from ocrmac.ocrmac import OCR
        from PIL import Image
    except ImportError:
        return None
    image = Image.open(io.BytesIO(page.get_pixmap(dpi=200).tobytes("png")))
    lines = []
    for text, _, (x, y, w, h) in OCR(image, language_preference=["ko-KR", "en-US"]).recognize():
        x0, x1 = x * page.rect.width, (x + w) * page.rect.width
        y1 = (1 - y) * page.rect.height
        height = h * page.rect.height
        lines.append(Line(text, x0, x1, y1 - height, y1, y1 - height * 0.2, height * 0.85, "", False, True))
    return lines


def _open(path: Path):
    # The bundled layout model adds seconds to every file and nothing here uses it.
    pymupdf._layout_enabled = False
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    try:
        document = pymupdf.open(path, filetype="pdf")
    except Exception as error:
        raise Unreadable("PDF 파일이 손상되어 열 수 없습니다. 다시 내보낸 뒤 시도해 주세요.") from error
    if document.needs_pass:
        raise Unreadable("암호가 걸린 PDF입니다. 암호를 해제해 저장한 뒤 다시 시도해 주세요.")
    if not document.page_count:
        raise Unreadable("PDF에 읽을 쪽이 없습니다. 다시 내보낸 뒤 시도해 주세요.")
    return document


def read(path: Path) -> Result:
    result = Result([], page_word="쪽")
    with _open(path) as document:
        runs = [page_runs(page) for page in document]
        pitch = hidden_pitch(runs)
        pages = []
        unread, recognised = [], []
        for number, (page, found) in enumerate(zip(document, runs, strict=True), 1):
            narrow(found, pitch)
            layout = _layout(number, page, found)
            if _is_picture(page, found):
                lines = _ocr(page)
                if lines:
                    layout.items = lines
                    recognised.append(number)
                elif lines is None or not found:
                    unread.append(number)
            pages.append(layout)
    if recognised:
        result.warnings.append(f"{', '.join(map(str, recognised))}쪽은 그림에서 글자를 인식했습니다.")
    if unread:
        result.warnings.append(f"{', '.join(map(str, unread))}쪽은 그림으로만 되어 있어 읽지 못했습니다.")

    lines = [i for p in pages for i in p.items if isinstance(i, Line)]
    lines += [i for p in pages for t in p.items if isinstance(t, _Table) for _, _, cell in t.cells for i in cell]
    if not lines:
        return result
    text = _Text(lines)
    weight: Counter = Counter()
    fonts: Counter = Counter()
    for line in lines:
        weight[round(line.size * 2) / 2] += len(line.text)
        fonts[line.font] += len(line.text)
    body_size = weight.most_common(1)[0][0]
    body_font = fonts.most_common(1)[0][0]

    paragraphs = []
    for page in pages:
        paragraphs += _page_paragraphs(page, text, body_size, body_font)
    result.drafts = [p.draft() for p in _rejoin(paragraphs, text, body_size)]
    return result


def _join(lines: list[Line], text: _Text) -> str:
    if all(line.mono for line in lines):
        return "\n".join(line.text for line in lines)
    joined = lines[0].text
    for previous, line in itertools.pairwise(lines):
        joined = text.join(joined, line, previous.spaced_end)
    return joined


def _role(paragraph: list[Line], page: _Page, text: str, body_size: float, body_font: str) -> Role:
    first = paragraph[0]
    if all(line.mono for line in paragraph) or ("□" in text and not re.search(r"[가-힣]|[A-Za-z]{3}", text)):
        return Role.CODE
    if len(text) > 80 or len(paragraph) > 2 or _SENTENCE_END.search(text) or _BULLET.match(text):
        return Role.BODY
    bigger = first.size >= body_size * 1.08
    capitals = bool(re.match(r"[IVX]{1,4}\.\s", text)) and text.isupper()
    marked = capitals or _HEADING.match(text) and (first.font != body_font or first.bold or bigger)
    if page.height >= page.width and (marked or ((bigger or first.bold) and len(text) > 1)):
        return Role.HEADING
    return Role.BODY


def _titles(paragraphs: list[_Paragraph], page: _Page, body_size: float) -> list[_Paragraph]:
    slide = page.width > page.height
    if not slide and page.number != 1:
        return []
    limit = page.height * (0.25 if slide else 0.4)
    top = [p for p in paragraphs if p.lines[0].y0 < limit and p.role is not Role.CELL and len(p.text) <= 200]
    top = [p for p in top if re.search(r"[가-힣A-Za-z]", p.text)]
    if not top:
        return []
    biggest = max(p.lines[0].size for p in top)
    if biggest < body_size * 1.15:
        return []
    if slide:
        return [next(p for p in top if p.lines[0].size >= biggest * 0.97)]
    return [p for p in top if p.lines[0].size >= biggest * 0.9]


def _rejoin(paragraphs: list[_Paragraph], text: _Text, body_size: float) -> list[_Paragraph]:
    """Join a paragraph that a column or page break cut in two, stepping over what floats between."""
    out: list[_Paragraph] = []
    open_end: _Paragraph | None = None
    for p in paragraphs:
        floats = p.role in (Role.CELL, Role.FURNITURE, Role.NOTE, Role.CODE) or _CAPTION.match(p.text)
        if floats or p.lines[0].size < 0.93 * body_size:
            out.append(p)
            continue
        if (
            open_end
            and p.role is Role.BODY
            and (p.page, p.column) != open_end.ends
            and not p.indented
            and not _BULLET.match(p.text)
            and not _NUMBERED.match(p.text)
            and abs(p.lines[0].size - open_end.lines[-1].size) < 0.08 * body_size
        ):
            open_end.text = text.join(open_end.text, p.lines[0], open_end.lines[-1].spaced_end, p.text)
            open_end.lines = open_end.lines + p.lines
            open_end.ends, open_end.full_end = (p.page, p.column), p.full_end
            p = open_end
        else:
            out.append(p)
        if p is not open_end:
            p.ends = (p.page, p.column)
        open_end = p if p.role is Role.BODY and p.full_end and not _SENTENCE_END.search(p.text) else None
    return out


def _page_paragraphs(page: _Page, text: _Text, body_size: float, body_font: str) -> list[_Paragraph]:
    slide = page.width > page.height
    streams, marks = _blocks(page) if slide else (_columns(page), {})
    paragraphs: list[_Paragraph] = []
    tables = [i for i in page.items if isinstance(i, _Table)]
    counts: Counter = Counter()
    table_number = 0
    for index, (column, item) in enumerate(_paragraphs(streams, slide, body_font)):
        if isinstance(item, _Table):
            table_number += 1
            label = f"표 {table_number}, " if len(tables) > 1 else "표 "
            for row, col, lines in sorted(item.cells, key=lambda c: c[:2]):
                for part in _cell_paragraphs(lines, body_font):
                    where = f"{label}{row}행 {col}열"
                    group = f"p{page.number}-t{table_number}"
                    paragraphs.append(_Paragraph(part, where, Role.CELL, group, _join(part, text), column=column))
            continue
        name = "" if slide else column
        counts[name] += 1
        where = f"{name} {counts[name]}번째 문단".strip()
        joined = _join(item, text)
        role = _role(item, page, joined, body_size, body_font)
        paragraphs.append(_Paragraph(item, where, role, f"p{page.number}-{index}", joined, column=column))
    labels: dict[int, str | None] = {}
    for p in paragraphs:
        group, card = marks.get(p.column, (None, None))
        if card is not None:
            labels.setdefault(card, card_label(p.text))
            if p.role is not Role.CELL:
                p.where = labels[card] or p.where
        if card is not None or group and p.role is not Role.CELL:
            p.group = f"p{page.number}-{group}"
    titles = _titles(paragraphs, page, body_size)
    for title in titles:
        title.role, title.where = Role.TITLE, "제목"
    if slide:
        paragraphs.sort(key=lambda p: p.role is not Role.TITLE)
    edges: dict[str, tuple[float, float]] = {}
    for p in paragraphs:
        x0, x1 = edges.get(p.column, (page.width, 0))
        edges[p.column] = min(x0, *(i.x0 for i in p.lines)), max(x1, *(i.x1 for i in p.lines))
    for p in paragraphs:
        first, last = p.lines[0], p.lines[-1]
        margin, right = edges[p.column]
        p.page = page.number
        p.indented = first.x0 - margin > 0.7 * first.size
        p.full_end = not slide and right - last.x1 < 1.2 * last.size
        if p.role is not Role.CELL:
            p.spot = (round(first.x0 / page.width * 50), round(first.y0 / page.height * 50))
            if first.y0 < 0.09 * page.height and len(p.text) < 80 and _PROCEEDINGS.search(p.text):
                p.role = Role.FURNITURE
            elif (
                p.role is Role.BODY
                and not slide
                and not _HEADING.match(p.text)
                and first.y0 > 0.75 * page.height
                and first.size < 0.93 * body_size
            ):
                p.role = Role.NOTE
    return paragraphs
