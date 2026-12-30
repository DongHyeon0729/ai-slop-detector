"""Markdown: each unit holds what a reader sees, with the source line it starts on."""

from __future__ import annotations

import re
from pathlib import Path

from markdown_it import MarkdownIt
from markdown_it.token import Token

from text_slop.document import Role
from text_slop.extract.base import Draft, Result
from text_slop.extract.html import blocks
from text_slop.extract.text import decode

_FRONT_MATTER = re.compile(r"\A---[ \t]*\n.*?\n(---|\.\.\.)[ \t]*(\n|\Z)", re.DOTALL)


def _visible(inline: Token) -> str:
    parts = []
    for child in inline.children or []:
        if child.type in ("text", "code_inline"):
            parts.append(child.content)
        elif child.type == "softbreak":
            parts.append(" ")
        elif child.type == "hardbreak":
            parts.append("\n")
    return "".join(parts)


def read(path: Path) -> Result:
    source = decode(path).replace("\r\n", "\n")
    source = _FRONT_MATTER.sub(lambda m: "\n" * m.group(0).count("\n"), source)
    tokens = MarkdownIt("commonmark").enable(["table", "strikethrough"]).parse(source)

    drafts: list[Draft] = []
    role = Role.BODY
    line = column = block = depth = 0
    for token in tokens:
        if token.map:
            line = token.map[0] + 1
        if token.level == 0 and token.nesting >= 0:
            block += 1
        where, group = f"{line}째 줄", f"b{block}"
        if token.type == "heading_open":
            role = Role.TITLE if token.tag == "h1" and not drafts else Role.HEADING
        elif token.type in ("th_open", "td_open"):
            role = Role.CELL
            column += 1
        elif token.type == "tr_open":
            column = 0
        elif token.type == "blockquote_open":
            depth += 1
        elif token.type == "blockquote_close":
            depth -= 1
        elif token.type in ("heading_close", "th_close", "td_close"):
            role = Role.BODY
        elif token.type in ("fence", "code_block"):
            drafts.append(Draft(token.content, Role.CODE, None, where, group))
        elif token.type == "html_block":
            for d in blocks(token.content, line):
                drafts.append(Draft(d.text, d.role, None, d.where, f"{group}-{d.group}"))
        elif token.type == "inline":
            if role is Role.CELL:
                where = f"{where} 표 {column}열"
            drafts.append(Draft(_visible(token), role, None, where, group))
    return Result(drafts)
