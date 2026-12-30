"""Plain text: blank lines separate paragraphs, and hard-wrapped lines are joined again."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from text_slop.document import Role
from text_slop.extract.base import Draft, Result, Unreadable

_MARKER = re.compile(r"^\s*([-*+•■□▪◦●○◆▶※·]\s*|\d{1,3}[.)]\s|[가-하][.)]\s|[①-⑳]|\[\d+\]\s|#+\s|>)")
_WRAP = 60  # display columns under which a line break is taken to be intentional


def decode(path: Path) -> str:
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    if b"\x00" in data[:4096]:
        even, odd = data[:4096:2].count(0), data[1:4096:2].count(0)
        if even or odd:
            encoding = "utf-16-le" if odd > even else "utf-16-be"
            return data.decode(encoding, errors="replace")
    for encoding in ("utf-8-sig", "cp949"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise Unreadable("글자 인코딩을 알 수 없습니다. UTF-8로 저장한 뒤 다시 시도해 주세요.")


def _columns(line: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in line)


def read(path: Path) -> Result:
    drafts: list[Draft] = []
    previous = ""
    block = 0
    for number, line in enumerate(decode(path).splitlines(), 1):
        line = line.rstrip()
        if not line.strip():
            previous = ""
            block += 1
            continue
        wrapped = previous and _columns(previous) >= _WRAP and not _MARKER.match(line)
        if wrapped and not previous.endswith((".", "!", "?", ":")):
            drafts[-1].text += " " + line.strip()
        else:
            drafts.append(Draft(line, Role.BODY, None, f"{number}째 줄", f"b{block}"))
        previous = line
    return Result(drafts)
