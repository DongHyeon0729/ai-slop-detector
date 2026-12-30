"""PowerPoint: one unit per paragraph, shapes in visual reading order."""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.enum.shapes import PP_PLACEHOLDER
from pptx.oxml.ns import qn

from text_slop.document import Role
from text_slop.extract.base import MONO, Draft, Result, Unreadable, clean, reading_rows
from text_slop.extract.layout import arrange, card_label

_M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
_DGM = "http://schemas.openxmlformats.org/drawingml/2006/diagram"
_TITLES = (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE, PP_PLACEHOLDER.VERTICAL_TITLE)
_RUNNING = (PP_PLACEHOLDER.FOOTER, PP_PLACEHOLDER.SLIDE_NUMBER, PP_PLACEHOLDER.DATE, PP_PLACEHOLDER.HEADER)
_PICTURE_SHARE = 0.04


@dataclass
class _Block:
    """The text of one shape, placed on the slide."""

    box: tuple[float, float, float, float]
    drafts: list[Draft] = field(default_factory=list)
    kind: str = "text"  # text, title, running, table, chart, diagram
    size: float | None = None


def _unwrap_alternates(root) -> None:
    for alternate in list(root.iter(f"{{{_MC}}}AlternateContent")):
        choice = alternate.find(f"{{{_MC}}}Choice")
        parent = alternate.getparent()
        if choice is not None:
            for child in list(choice):
                alternate.addprevious(child)
        parent.remove(alternate)
    # python-pptx cannot wrap ink and other content parts as shapes.
    for part in list(root.iter(qn("p:contentPart"))):
        part.getparent().remove(part)


def _text(paragraph) -> str:
    parts = []
    for node in paragraph.iter(qn("a:t"), qn("a:br"), f"{{{_M}}}t"):
        parts.append("\n" if node.tag == qn("a:br") else node.text or "")
    return "".join(parts)


def _is_code(paragraph, body) -> bool:
    default = None
    for found in (paragraph.find(f"{qn('a:pPr')}/{qn('a:defRPr')}/{qn('a:latin')}"),
                  body.find(f"{qn('a:lstStyle')}//{qn('a:latin')}")):  # fmt: skip
        if found is not None:
            default = found.get("typeface")
            break
    mono = total = 0
    for run in paragraph.iter(qn("a:r")):
        length = len((run.findtext(qn("a:t")) or "").strip())
        latin = run.find(f"{qn('a:rPr')}/{qn('a:latin')}")
        face = latin.get("typeface") if latin is not None else default
        total += length
        mono += length if face and MONO.search(face) else 0
    return mono * 2 > total


def _size(paragraph) -> float | None:
    sizes = [int(r.get("sz")) / 100 for r in paragraph.iter(qn("a:rPr"), qn("a:defRPr")) if r.get("sz")]
    return max(sizes, default=None)


def _paragraphs(body, role: Role, page: int, where: str, group: str, spot) -> list[Draft]:
    drafts = []
    for paragraph in body.findall(qn("a:p")):
        text = _text(paragraph)
        if not clean(text):
            continue
        actual = Role.CODE if role is not Role.FURNITURE and _is_code(paragraph, body) else role
        fields = [f.get("type", "") for f in paragraph.iter(qn("a:fld"))]
        if any(f == "slidenum" or f.startswith("datetime") for f in fields) and len(clean(text)) < 20:
            actual = Role.FURNITURE
        drafts.append(Draft(text, actual, page, where, group, spot))
    return drafts


def _diagram(shape, part, page: int, group: str) -> list[Draft]:
    ids = shape._element.find(f".//{{{_DGM}}}relIds")
    data = etree.fromstring(part.related_part(ids.get(qn("r:dm"))).blob, etree.XMLParser(resolve_entities=False))
    points = {p.get("modelId"): p for p in data.iter(f"{{{_DGM}}}pt")}
    children: dict[str, list[tuple[int, str]]] = {}
    for link in data.iter(f"{{{_DGM}}}cxn"):
        if link.get("type", "parOf") == "parOf":
            children.setdefault(link.get("srcId"), []).append((int(link.get("srcOrd", 0)), link.get("destId")))

    ordered, seen = [], set()

    def visit(key: str) -> None:
        if key in seen or key not in points:
            return
        seen.add(key)
        ordered.append(points[key])
        for _, child in sorted(children.get(key, [])):
            visit(child)

    for key, point in points.items():
        if point.get("type") == "doc":
            visit(key)

    drafts = []
    for point in ordered:
        body = point.find(f"{{{_DGM}}}t")
        if point.get("type") in (None, "node", "asst") and body is not None:
            where = f"도해(SmartArt) {len(drafts) + 1}번째 항목"
            drafts += _paragraphs(body, Role.BODY, page, where, group, None)
    return drafts


class _Slide:
    def __init__(self, slide, page: int, width: int, height: int) -> None:
        self.slide, self.page, self.width, self.height = slide, page, width, height
        self.blocks: list[_Block] = []
        self.pictures = 0
        self.panels: list[tuple[float, float, float, float]] = []

    def walk(self, shapes, move) -> None:
        for shape in shapes:
            element = shape._element
            name = etree.QName(element).localname
            left, top = shape.left or 0, shape.top or 0
            box = move(left, top, left + (shape.width or 0), top + (shape.height or 0))
            if name == "grpSp" or name in ("sp", "pic") and not shape.is_placeholder:
                self.panels.append(box)
            if name == "grpSp":
                self.walk(shape.shapes, self._inside(element, move))
                continue
            kind = shape.placeholder_format.type if shape.is_placeholder else None
            if name == "pic" or element.find(f"{qn('p:spPr')}/{qn('a:blipFill')}") is not None:
                area = (box[2] - box[0]) * (box[3] - box[1])
                self.pictures += area >= self.width * self.height * _PICTURE_SHARE
            self.add(shape, element, kind, box)

    @staticmethod
    def _inside(group, move):
        frame = group.find(f"{qn('p:grpSpPr')}/{qn('a:xfrm')}")
        if frame is None or frame.find(qn("a:chExt")) is None:
            return move

        def get(tag: str, *names: str) -> list[int]:
            return [int(frame.find(qn(tag)).get(n)) for n in names]

        x, y = get("a:off", "x", "y")
        width, height = get("a:ext", "cx", "cy")
        cx, cy = get("a:chOff", "x", "y")
        cwidth, cheight = get("a:chExt", "cx", "cy")
        sx, sy = width / (cwidth or 1), height / (cheight or 1)
        return lambda x0, y0, x1, y1: move(
            x + (x0 - cx) * sx, y + (y0 - cy) * sy, x + (x1 - cx) * sx, y + (y1 - cy) * sy
        )

    def add(self, shape, element, kind, box) -> None:
        group = f"s{self.page}-{shape.shape_id}-{len(self.blocks)}"
        spot = (round(box[0] / self.width * 50), round(box[1] / self.height * 50))
        block = _Block(box)
        body = element.find(qn("p:txBody"))
        if getattr(shape, "has_table", False) and shape.has_table:
            block.kind = "table"
            for row, cells in enumerate(shape.table.rows, 1):
                for column, cell in enumerate(cells.cells, 1):
                    if not cell.is_spanned and cell._tc.txBody is not None:
                        where = f"표 {row}행 {column}열"
                        block.drafts += _paragraphs(cell._tc.txBody, Role.CELL, self.page, where, group, None)
        elif getattr(shape, "has_chart", False) and shape.has_chart:
            block.kind = "chart"
            chart = shape.chart
            if chart.has_title and chart.chart_title.has_text_frame:
                title = chart.chart_title.text_frame._txBody
                block.drafts = _paragraphs(title, Role.BODY, self.page, "차트 제목", group, None)
        elif element.find(f".//{{{_DGM}}}relIds") is not None:
            block.kind = "diagram"
            block.drafts = _diagram(shape, self.slide.part, self.page, group)
        elif body is not None:
            role = Role.BODY
            if kind in _TITLES:
                block.kind, role = "title", Role.TITLE
            elif kind in _RUNNING:
                block.kind, role = "running", Role.FURNITURE
            block.drafts = _paragraphs(body, role, self.page, "", group, spot)
            sizes = [s for p in body.findall(qn("a:p")) if (s := _size(p))]
            block.size = max(sizes, default=None)
        if block.drafts:
            self.blocks.append(block)

    def ordered(self) -> list[Draft]:
        blocks = reading_rows(self.blocks, lambda b: b.box)
        if not any(b.kind == "title" for b in blocks):
            self._guess_title(blocks)
        titles = [b for b in blocks if b.kind == "title"]
        rest = [b for b in blocks if b.kind != "title"]
        placed = arrange([b.box for b in rest], self.panels, self.width, self.height)
        for block in titles:
            for draft in block.drafts:
                draft.where = "제목"
        number = table = 0
        tables = sum(b.kind == "table" for b in rest)
        labels: dict[int, str | None] = {}
        drafts = [d for block in titles for d in block.drafts]
        for place in placed:
            block = rest[place.index]
            table += block.kind == "table"
            number += block.kind == "text"
            if place.card is not None and place.card not in labels:
                labels[place.card] = card_label(clean(block.drafts[0].text))
            for index, draft in enumerate(block.drafts, 1):
                if block.kind == "table" and tables > 1:
                    draft.where = f"표 {table}, {draft.where.removeprefix('표 ')}"
                elif block.kind == "running":
                    draft.where = "바닥글"
                elif block.kind == "text":
                    draft.where = f"{number}번째 글상자" + (f" {index}번째 문단" if len(block.drafts) > 1 else "")
                if place.card is not None and block.kind == "text":
                    draft.where = labels[place.card] or draft.where
                if place.card is not None or place.group and block.kind != "table":
                    draft.group = f"s{self.page}-{place.group}"
            drafts += block.drafts
        return drafts

    def _guess_title(self, blocks: list[_Block]) -> None:
        texts = [b for b in blocks if b.kind == "text"]
        sized = [b for b in texts if b.size]
        if not sized:
            return
        best = max(sized, key=lambda b: b.size)
        others = [b.size or 18 for b in texts if b is not best]
        short = len(best.drafts) <= 2 and sum(len(d.text) for d in best.drafts) <= 80
        if short and best.box[1] < self.height / 4 and (not others or best.size >= 1.2 * statistics.median(others)):
            best.kind = "title"
            for draft in best.drafts:
                draft.role = Role.TITLE


def read(path: Path) -> Result:
    with path.open("rb") as stream:
        if stream.read(8).startswith(b"\xd0\xcf\x11\xe0"):
            raise Unreadable("암호가 걸린 파일입니다. 암호를 해제해 저장한 뒤 다시 시도해 주세요.")
    presentation = Presentation(str(path))
    width, height = presentation.slide_width, presentation.slide_height
    result = Result([], page_word="슬라이드")
    hidden, pictures = [], 0
    for page, slide in enumerate(presentation.slides, 1):
        if slide._element.get("show") in ("0", "false"):
            hidden.append(page)
            continue
        _unwrap_alternates(slide._element)
        reader = _Slide(slide, page, width, height)
        reader.walk(slide.shapes, lambda *box: box)
        result.drafts += reader.ordered()
        pictures += reader.pictures
        if slide.has_notes_slide and (frame := slide.notes_slide.notes_text_frame) is not None:
            result.drafts += _paragraphs(frame._txBody, Role.NOTE, page, "발표자 노트", f"s{page}-note", None)
    if hidden:
        pages = ", ".join(map(str, hidden))
        result.warnings.append(f"숨긴 슬라이드({pages})는 검사하지 않았습니다.")
    if pictures:
        result.warnings.append(f"그림 {pictures}개에 든 글자는 검사하지 않았습니다.")
    return result
