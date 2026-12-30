"""HTML: one unit per block element, with the source line it starts on."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

from text_slop.document import Role
from text_slop.extract.base import Draft, Result
from text_slop.extract.text import decode

_SKIP = {"script", "style", "template", "svg", "noscript", "title"}
_BLOCK = {
    "address",
    "article",
    "aside",
    "blockquote",
    "body",
    "caption",
    "dd",
    "details",
    "dialog",
    "div",
    "dl",
    "dt",
    "fieldset",
    "figcaption",
    "figure",
    "footer",
    "form",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "header",
    "hr",
    "li",
    "main",
    "nav",
    "ol",
    "p",
    "pre",
    "section",
    "summary",
    "table",
    "tbody",
    "td",
    "tfoot",
    "th",
    "thead",
    "tr",
    "ul",
}
_CHARSET = re.compile(rb"charset=[\"']?([\w-]+)", re.IGNORECASE)


class _Blocks(HTMLParser):
    def __init__(self, first_line: int) -> None:
        super().__init__()
        self.first_line = first_line
        self.drafts: list[Draft] = []
        self.parts: list[str] = []
        self.open: list[str] = []
        self.skipping = 0
        self.line = 0
        self.group = 0

    def flush(self) -> None:
        text = "".join(self.parts)
        self.parts = []
        if not text.strip():
            return
        role = Role.BODY
        for tag in reversed(self.open):
            if tag == "pre":
                role = Role.CODE
            elif tag in ("td", "th"):
                role = Role.CELL
            elif re.fullmatch(r"h[1-6]", tag):
                role = Role.TITLE if tag == "h1" and not self.drafts else Role.HEADING
            elif tag in ("nav", "footer"):
                role = Role.FURNITURE
            else:
                continue
            break
        self.drafts.append(Draft(text, role, None, f"{self.line}째 줄", f"b{self.group}"))

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self.skipping += 1
        elif tag == "br":
            self.parts.append("\n")
        elif tag in _BLOCK:
            self.flush()
            if tag in ("ul", "ol", "table", "div", "p", "section"):
                self.group += 1
            if tag != "hr":
                self.open.append(tag)

    def handle_endtag(self, tag):
        if tag in _SKIP:
            self.skipping = max(0, self.skipping - 1)
        elif tag in _BLOCK:
            self.flush()
            if tag in self.open:
                del self.open[len(self.open) - 1 - self.open[::-1].index(tag) :]

    def handle_data(self, data):
        if self.skipping:
            return
        if not "".join(self.parts).strip():
            if not data.strip():
                return
            leading = data[: len(data) - len(data.lstrip())]
            self.line = self.first_line + self.getpos()[0] - 1 + leading.count("\n")
        self.parts.append(data if "pre" in self.open else re.sub(r"\s+", " ", data))


def blocks(source: str, first_line: int = 1) -> list[Draft]:
    parser = _Blocks(first_line)
    parser.feed(source)
    parser.close()
    parser.flush()
    return parser.drafts


def read(path: Path) -> Result:
    data = path.read_bytes()
    declared = _CHARSET.search(data[:2048])
    try:
        source = data.decode(declared.group(1).decode()) if declared else decode(path)
    except (LookupError, UnicodeDecodeError):
        source = decode(path)
    return Result(blocks(source))
