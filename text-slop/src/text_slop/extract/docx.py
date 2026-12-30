"""Word: paragraphs and tables in body order, with footnotes and text boxes after their paragraph."""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from lxml import etree

from text_slop.document import Role
from text_slop.extract.base import MONO, Result, Unreadable
from text_slop.extract.flow import Flow

_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
_M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
# Deleted and moved-away text, comments, and the second copy of every drawing.
_DROPPED = {qn("w:del"), qn("w:moveFrom"), f"{{{_MC}}}Fallback"}
_HEADING = re.compile(r"^(heading|제목|개요)\s*\d", re.IGNORECASE)
_TITLE = re.compile(r"^(title|제목|paper ?title|논문 ?제목)$", re.IGNORECASE)


def _walk(element):
    for child in element:
        if child.tag in _DROPPED:
            continue
        yield child
        if child.tag != qn("w:txbxContent"):
            yield from _walk(child)


def _value(element, path: str) -> str | None:
    found = element.find("/".join(qn(p) for p in path.split("/")))
    return None if found is None else found.get(qn("w:val"))


class _Reader:
    def __init__(self, document) -> None:
        self.flow = Flow()
        self.styles = {}
        for style in document.styles.element.findall(qn("w:style")):
            self.styles[style.get(qn("w:styleId"))] = style
        self.footnotes = {}
        for relation in document.part.rels.values():
            if relation.reltype.endswith(("/footnotes", "/endnotes")):
                root = etree.fromstring(relation.target_part.blob, etree.XMLParser(resolve_entities=False))
                kind = relation.reltype.rsplit("/", 1)[1].removesuffix("s")
                for note in root.findall(qn(f"w:{kind}")):
                    paragraphs = (self._text(p) for p in note.iter(qn("w:p")))
                    self.footnotes[kind, note.get(qn("w:id"))] = "\n".join(paragraphs)
        self.in_contents = 0

    def _chain(self, style_id):
        seen = set()
        while style_id in self.styles and style_id not in seen:
            seen.add(style_id)
            yield self.styles[style_id]
            style_id = _value(self.styles[style_id], "w:basedOn")

    def _text(self, paragraph) -> str:
        parts = []
        for node in _walk(paragraph):
            if node.tag in (qn("w:t"), f"{{{_M}}}t"):
                parts.append(node.text or "")
            elif node.tag in (qn("w:br"), qn("w:cr")) and node.get(qn("w:type")) not in ("page", "column"):
                parts.append("\n")
            elif node.tag == qn("w:tab"):
                if node.getparent().tag == qn("w:r"):
                    parts.append(" ")
            elif node.tag == qn("w:noBreakHyphen"):
                parts.append("-")
        return "".join(parts)

    def _role(self, paragraph) -> tuple[Role, bool]:
        """The role of a paragraph and whether it is an entry of the table of contents."""
        style_id = _value(paragraph, "w:pPr/w:pStyle")
        chain = list(self._chain(style_id))
        names = [_value(s, "w:name") or "" for s in chain]
        if names and re.match(r"(toc|table of figures|차례)", names[0], re.IGNORECASE):
            return Role.BODY, True
        level = _value(paragraph, "w:pPr/w:outlineLvl")
        level = level or next((v for s in chain if (v := _value(s, "w:pPr/w:outlineLvl"))), None)
        if any(_TITLE.match(n) for n in names[:1]):
            return Role.TITLE, False
        if any(_HEADING.match(n) for n in names) or (level is not None and int(level) < 9):
            return Role.HEADING, False
        if any(re.search(r"code|source|코드|html preformatted", n, re.IGNORECASE) for n in names[:1]):
            return Role.CODE, False
        style_face = next((f.get(qn("w:ascii")) for s in chain for f in s.iter(qn("w:rFonts"))), None)
        mono = total = 0
        for run in _walk(paragraph):
            if run.tag != qn("w:r"):
                continue
            length = len("".join(t.text or "" for t in run.findall(qn("w:t"))).strip())
            fonts = run.find(f"{qn('w:rPr')}/{qn('w:rFonts')}")
            face = (fonts.get(qn("w:ascii")) if fonts is not None else None) or style_face
            total += length
            mono += length if face and MONO.search(face) else 0
        return (Role.CODE if mono * 2 > total else Role.BODY), False

    def paragraph(self, paragraph, cell: tuple[int, int, int] | None = None) -> None:
        # A TOC field spans many paragraphs, so its depth has to be followed across them.
        contents = self.in_contents > 0
        for node in _walk(paragraph):
            if node.tag == qn("w:instrText") and (node.text or "").strip().startswith("TOC"):
                self.in_contents = max(self.in_contents, 1)
                contents = True
            elif self.in_contents and node.tag == qn("w:fldChar"):
                kind = node.get(qn("w:fldCharType"))
                self.in_contents += {"begin": 1, "end": -1}.get(kind, 0)
        role, entry = self._role(paragraph)
        if contents or entry:
            return
        text = self._text(paragraph)
        if cell:
            self.flow.cell(text, *cell, role=Role.CODE if role is Role.CODE else Role.CELL)
        else:
            self.flow.paragraph(text, role)
        for node in _walk(paragraph):
            if node.tag == qn("w:txbxContent"):
                for inner in node.iter(qn("w:p")):
                    self.flow.aside(self._text(inner), "글상자", Role.BODY)
            elif node.tag in (qn("w:footnoteReference"), qn("w:endnoteReference")):
                kind = etree.QName(node).localname.removesuffix("Reference")
                self.flow.aside(self.footnotes.get((kind, node.get(qn("w:id"))), ""), "각주", Role.NOTE)

    def body(self, element) -> None:
        for child in element:
            if child.tag == qn("w:p"):
                self.paragraph(child)
            elif child.tag == qn("w:tbl"):
                self.table(child)
            elif child.tag == qn("w:sdt"):
                gallery = child.find(f".//{qn('w:docPartGallery')}")
                content = child.find(qn("w:sdtContent"))
                if content is not None and (gallery is None or "Contents" not in gallery.get(qn("w:val"), "")):
                    self.body(content)
            elif child.tag not in _DROPPED:
                self.body(child)

    def table(self, table) -> None:
        number = self.flow.table()
        for row, line in enumerate(table.iter(qn("w:tr")), 1):
            if next(line.iterancestors(qn("w:tbl"))) is not table:
                continue
            column = 1
            for cell in (c for c in line.iter(qn("w:tc")) if next(c.iterancestors(qn("w:tbl"))) is table):
                merged = cell.find(f"{qn('w:tcPr')}/{qn('w:vMerge')}")
                if merged is None or merged.get(qn("w:val")) == "restart":
                    for part in cell.iter(qn("w:p"), qn("w:tbl")):
                        if next(part.iterancestors(qn("w:tc"))) is not cell:
                            continue
                        if part.tag == qn("w:tbl"):
                            self.table(part)
                        else:
                            self.paragraph(part, (number, row, column))
                column += int(_value(cell, "w:tcPr/w:gridSpan") or 1)


def read(path: Path) -> Result:
    with path.open("rb") as stream:
        if stream.read(8).startswith(b"\xd0\xcf\x11\xe0"):
            raise Unreadable("암호가 걸린 파일입니다. 암호를 해제해 저장한 뒤 다시 시도해 주세요.")
    document = Document(str(path))
    reader = _Reader(document)
    reader.body(document.element.body)
    return Result(reader.flow.drafts)
