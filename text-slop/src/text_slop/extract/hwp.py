"""HWP 5.0: an OLE file whose body streams are a tree of binary records."""

from __future__ import annotations

import re
import struct
import zlib
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import olefile

from text_slop.document import Role
from text_slop.extract.base import Result, Unreadable
from text_slop.extract.flow import Flow

_STYLE, _PARA, _PARA_TEXT, _CTRL, _LIST, _TABLE = 26, 66, 67, 71, 72, 77
# Control codes below 32 that are one code unit long. Every other one takes eight.
_SINGLE = {0, 10, 13, *range(24, 32)}
_SHOWN = {9: " ", 10: "\n", 24: "-", 30: " ", 31: " "}
_LIMIT = 200_000_000
_AUTO_NUMBER = 18


@dataclass
class Record:
    tag: int
    data: bytes
    children: list[Record] = field(default_factory=list)


def records(stream: bytes) -> list[Record]:
    """The record tree of a decompressed stream."""
    roots: list[Record] = []
    open_at: list[Record] = []
    offset = 0
    while offset + 4 <= len(stream):
        header = int.from_bytes(stream[offset : offset + 4], "little")
        tag, level, size = header & 0x3FF, header >> 10 & 0x3FF, header >> 20
        offset += 4
        if size == 0xFFF:
            size = int.from_bytes(stream[offset : offset + 4], "little")
            offset += 4
        record = Record(tag, stream[offset : offset + size])
        offset += size
        del open_at[level:]
        (open_at[-1].children if open_at else roots).append(record)
        open_at.append(record)
    return roots


def paragraph_text(data: bytes, numbers: Iterator[int] | None = None) -> str:
    """The text of a paragraph. `numbers` are its automatic numbers, which the text only marks."""
    units = struct.unpack(f"<{len(data) // 2}H", data[: len(data) // 2 * 2])
    out = bytearray()
    index = 0
    while index < len(units):
        code = units[index]
        if code >= 32:
            out += code.to_bytes(2, "little")
            index += 1
        else:
            shown = str(next(numbers, "")) if code == _AUTO_NUMBER and numbers else _SHOWN.get(code, "")
            out += shown.encode("utf-16-le")
            index += 1 if code in _SINGLE else 8
    return out.decode("utf-16-le", errors="replace")


def read_section(stream: bytes, flow: Flow, outline: set[int] = frozenset()) -> None:
    def paragraph(record: Record, cell: tuple[int, int, int] | None) -> None:
        text = _text(record)
        if cell:
            flow.cell(text, *cell)
        else:
            style = record.data[10] if len(record.data) > 10 else -1
            flow.paragraph(text, Role.HEADING if style in outline and len(text) < 80 else Role.BODY)
        for child in record.children:
            if child.tag == _CTRL:
                control(child, cell)

    def control(record: Record, cell) -> None:
        kind = record.data[:4][::-1]
        if kind in (b"head", b"foot", b"tcmt"):
            return
        if kind == b"tbl ":
            number, inside = flow.table(), False
            current = cell
            for child in record.children:
                if child.tag == _TABLE:
                    inside = True
                elif child.tag == _LIST:
                    current = cell
                    if inside and len(child.data) >= 12:
                        column, row = struct.unpack_from("<HH", child.data, 8)
                        current = (number, row + 1, column + 1)
                elif child.tag == _PARA:
                    paragraph(child, current)
        elif kind in (b"fn  ", b"en  "):
            flow.aside("\n".join(_text(r) for r in _all(record) if r.tag == _PARA), "각주", Role.NOTE)
        else:
            walk(record.children, cell)

    def walk(siblings: list[Record], cell) -> None:
        for record in siblings:
            if record.tag == _PARA:
                paragraph(record, cell)
            elif record.tag == _CTRL:
                control(record, cell)
            else:
                walk(record.children, cell)

    walk(records(stream), None)


def _text(paragraph: Record) -> str:
    controls = (c.data for c in paragraph.children if c.tag == _CTRL and c.data[:4] == b"onta")
    numbers = (int.from_bytes(data[8:10], "little") for data in controls)
    return "".join(paragraph_text(c.data, numbers) for c in paragraph.children if c.tag == _PARA_TEXT)


def _all(record: Record):
    for child in record.children:
        yield child
        yield from _all(child)


def _inflate(data: bytes, compressed: bool) -> bytes:
    if not compressed:
        return data
    engine = zlib.decompressobj(-15)
    out = engine.decompress(data, _LIMIT)
    if engine.unconsumed_tail:
        raise Unreadable("파일이 너무 커서 읽을 수 없습니다. 문서를 나눠 저장해 주세요.")
    return out


def read(path: Path) -> Result:
    if not olefile.isOleFile(str(path)):
        raise Unreadable("한글 5.0 형식이 아닙니다. 한글에서 hwpx 또는 PDF로 저장한 뒤 다시 시도해 주세요.")
    with olefile.OleFileIO(str(path)) as ole:
        header = ole.openstream("FileHeader").read() if ole.exists("FileHeader") else b""
        if not header.startswith(b"HWP Document File") or len(header) < 40:
            raise Unreadable("한글 5.0 형식이 아닙니다. 한글에서 hwpx 또는 PDF로 저장한 뒤 다시 시도해 주세요.")
        flags = int.from_bytes(header[36:40], "little")
        if flags & 0b10:
            raise Unreadable("암호가 걸린 파일입니다. 암호를 해제해 저장한 뒤 다시 시도해 주세요.")
        if flags & 0b100:
            raise Unreadable("배포용 문서는 읽을 수 없습니다. 원본 문서나 PDF를 사용해 주세요.")
        compressed = bool(flags & 1)
        outline = set()
        info = records(_inflate(ole.openstream("DocInfo").read(), compressed))
        styles = [r for root in info for r in (root, *_all(root)) if r.tag == _STYLE]
        for index, style in enumerate(styles):
            length = int.from_bytes(style.data[:2], "little")
            if re.match("개요|Outline", style.data[2 : 2 + length * 2].decode("utf-16-le", errors="replace")):
                outline.add(index)
        sections = [entry for entry in ole.listdir() if entry[0] == "BodyText"]
        flow = Flow()
        for entry in sorted(sections, key=lambda e: int(re.search(r"\d+", e[1]).group())):
            read_section(_inflate(ole.openstream(entry).read(), compressed), flow, outline)
    return Result(flow.drafts)
