"""HWPX: a zip of OWPML XML, one file per section."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

from lxml import etree

from text_slop.document import Role
from text_slop.extract.base import Result, Unreadable
from text_slop.extract.flow import Flow

_LIMIT = 200_000_000
_SKIPPED = {"secPr", "header", "footer", "hiddenComment", "memogroup", "equation", "shapeComment", "parameters"}


def _name(element) -> str:
    return etree.QName(element).localname if isinstance(element.tag, str) else ""


def _xml(archive: zipfile.ZipFile, name: str):
    if archive.getinfo(name).file_size > _LIMIT:
        raise Unreadable("파일이 너무 커서 읽을 수 없습니다. 문서를 나눠 저장해 주세요.")
    return etree.fromstring(archive.read(name), etree.XMLParser(resolve_entities=False, huge_tree=False))


class _Reader:
    def __init__(self, outline: set[str]) -> None:
        self.flow = Flow()
        self.outline = outline
        self.deleted = False

    def paragraph(self, paragraph, cell: tuple[int, int, int] | None = None) -> None:
        parts: list[str] = []
        objects = []

        def take(text: str | None) -> None:
            if text and not self.deleted:
                parts.append(text)

        def walk(element) -> None:
            for child in element:
                name = _name(child)
                if name == "t":
                    take(child.text)
                    for mark in child:
                        kind = _name(mark)
                        if kind in ("lineBreak", "tab", "nbSpace", "fwSpace", "hyphen"):
                            take({"lineBreak": "\n", "hyphen": "-"}.get(kind, " "))
                        elif kind in ("deleteBegin", "deleteEnd"):
                            self.deleted = kind == "deleteBegin"
                        take(mark.tail)
                elif name == "autoNum":
                    take(child.get("num"))
                elif name in ("tbl", "drawText", "footNote", "endNote", "caption"):
                    objects.append(child)
                elif name not in _SKIPPED:
                    walk(child)

        for run in paragraph:
            if _name(run) == "run":
                walk(run)
        text = "".join(parts)
        if cell:
            self.flow.cell(text, *cell)
        else:
            heading = paragraph.get("styleIDRef") in self.outline and len(text) < 80
            self.flow.paragraph(text, Role.HEADING if heading else Role.BODY)
        for element in objects:
            self.object(element)

    def object(self, element) -> None:
        name = _name(element)
        if name == "tbl":
            for caption in (c for c in element if _name(c) == "caption"):
                self.object(caption)
            number = self.flow.table()
            for row, line in enumerate((r for r in element if _name(r) == "tr"), 1):
                for column, cell in enumerate((c for c in line if _name(c) == "tc"), 1):
                    address = next((a for a in cell if _name(a) == "cellAddr"), None)
                    at = (row, column)
                    if address is not None:
                        at = (int(address.get("rowAddr")) + 1, int(address.get("colAddr")) + 1)
                    for paragraph in _paragraphs(cell):
                        self.paragraph(paragraph, (number, *at))
        elif name in ("drawText", "caption"):
            for paragraph in _paragraphs(element):
                self.paragraph(paragraph)
        else:
            text = "\n".join("".join(t.itertext()) for t in element.iter() if _name(t) == "t")
            self.flow.aside(text, "각주", Role.NOTE)


def _paragraphs(element):
    for child in element:
        if _name(child) == "p":
            yield child
        elif _name(child) == "subList":
            yield from _paragraphs(child)


def read(path: Path) -> Result:
    with path.open("rb") as stream:
        if stream.read(8).startswith(b"\xd0\xcf\x11\xe0"):
            raise Unreadable("암호가 걸린 파일입니다. 암호를 해제해 저장한 뒤 다시 시도해 주세요.")
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if "META-INF/manifest.xml" in names and b"encryption-data" in archive.read("META-INF/manifest.xml"):
            raise Unreadable("암호가 걸린 파일입니다. 암호를 해제해 저장한 뒤 다시 시도해 주세요.")
        outline: set[str] = set()
        if "Contents/header.xml" in names:
            for style in _xml(archive, "Contents/header.xml").iter():
                if _name(style) == "style" and re.match(r"개요|Outline", style.get("name", "")):
                    outline.add(style.get("id"))
        sections = [n for n in names if re.fullmatch(r"Contents/section\d+\.xml", n)]
        if not sections:
            raise Unreadable("한글 문서의 본문이 없습니다. 한글에서 다시 저장해 주세요.")
        reader = _Reader(outline)
        for name in sorted(sections, key=lambda n: int(re.search(r"\d+", n).group())):
            for paragraph in _paragraphs(_xml(archive, name)):
                reader.paragraph(paragraph)
    return Result(reader.flow.drafts)
