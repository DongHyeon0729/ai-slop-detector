"""The report a person reads and the same findings as data."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date

from .document import Document, Span
from .finding import Finding
from .kinds import KINDS
from .language import document_words, sentence_at

_MARKUP = re.compile(r"[\\`*<]|(?<!\w)_|_(?!\w)|\[(?=[^\]]*\]\()")
_BLOCK = re.compile(r"^(\d+(?=[.)]\s)|(?=#{1,6}\s|[-+]\s|>))")  # would start a heading, a list or a quote
_LONG = 160


def _plain(text: str) -> str:
    """Only what Markdown would take for markup is escaped, so that the file also reads well as it is."""
    text = _MARKUP.sub(r"\\\g<0>", re.sub(r"\s+", " ", text))
    return text.replace("~", "\\~") if text.count("~") > 1 else text


def _marked(span: Span) -> str:
    """The sentence with the marked part in bold. Long sentences are cut around it."""
    text = span.unit.text
    around = sentence_at(span.unit, span.start, span.end)
    # Bold only works between spaces, so particles and punctuation that touch the part are taken in.
    start = around.start + len(re.match(r"(.*\s)?", text[around.start : span.start], re.DOTALL)[0])
    end = span.end + len(re.match(r"\S*", text[span.end : around.end])[0])
    before, after = text[around.start : start], text[end : around.end]
    if not before.strip() and not after.strip():
        return _plain(around.quote)
    room = max(20, (_LONG - (end - start)) // 2)
    before = before if len(before) <= room else "…" + before[-room:].lstrip()
    after = after if len(after) <= room else after[:room].rstrip() + "…"
    # The marks are put in last, or they would be escaped.
    whole = _plain(f"{before}\0{text[start:end].strip()}\0{after}")
    return whole.replace("\0", "**")


def _names(finding: Finding) -> str:
    return ", ".join(KINDS[k].name for k in (finding.kind_id, *finding.also))


def _places(document: Document, finding: Finding) -> list[str]:
    if finding.kind_id != "symbol":
        return [f"- {document.place(s.unit)}: {_marked(s)}" for s in finding.spans]
    pages: defaultdict[str, list[str]] = defaultdict(list)
    for s in finding.spans:
        page = document.page_name(s.unit.page) if s.unit.page is not None else s.unit.where
        pages[page].append(f"“{_plain(s.quote.strip())}”")
    return [f"- {page}: {', '.join(quotes)}" for page, quotes in pages.items()]


def _block(document: Document, number: int, finding: Finding) -> list[str]:
    doubt = "" if finding.sure else " (의심)"
    if finding.kind_id == "symbol":
        return [f"**{number}. {finding.kind.name}**{doubt} · {finding.reason}", "", *_places(document, finding), ""]
    if len(finding.spans) == 1:
        where = finding.first.unit.where
        title = f"**{number}. {_names(finding)}**{doubt}" + (f" · {where}" if where else "")
        quote = _BLOCK.sub(r"\1\\", _marked(finding.first))
        return [title, "", f"> {quote}", "", finding.reason, ""]
    count = f"{len(finding.spans)}곳"
    return [
        f"**{number}. {_names(finding)}**{doubt} · {count}",
        "",
        finding.reason,
        "",
        *_places(document, finding),
        "",
    ]


def _size(document: Document) -> str:
    pages = {u.page for u in document.units if u.page is not None}
    unit = {"슬라이드": "슬라이드 {}장", "쪽": "{}쪽"}.get(document.page_word)
    return (unit.format(len(pages)) + ", " if unit and pages else "") + f"{document_words(document):,}단어"


def numbered(findings: list[Finding]) -> tuple[list[tuple[int, Finding]], list[tuple[int, Finding]]]:
    """Findings that run through the document, strongest first and symbols last, then the ones in one place."""
    across = [f for f in findings if len({s.unit.page or s.unit.index for s in f.spans}) > 1]
    single = [f for f in findings if f not in across]
    across.sort(key=lambda f: (f.kind_id == "symbol", -f.grade, -len(f.spans)))
    pairs = list(enumerate([*across, *single], 1))
    return pairs[: len(across)], pairs[len(across) :]


def summary(findings: list[Finding]) -> list[str]:
    sure = sum(f.sure for f in findings)
    lines = [f"확실 {sure}건, 의심 {len(findings) - sure}건"]
    kinds = Counter(f.kind.name for f in findings if f.sure) or Counter(f.kind.name for f in findings)
    if kinds:
        lines.append("많이 나온 종류: " + ", ".join(f"{name} {n}건" for name, n in kinds.most_common(4)))
    return lines


def markdown(document: Document, findings: list[Finding], read_by_ai: bool) -> str:
    across, single = numbered(findings)
    out = [
        "# 텍스트 슬롭 검사 결과",
        "",
        f"- 문서: {_plain(document.name)} ({_size(document)})",
        *(f"- {line}" for line in summary(findings)),
        f"- 검사한 날: {date.today().isoformat()}",
        "",
        "확실은 꼼꼼한 검토자라면 지적할 곳이다. 의심은 기준에 해당하지만 넘어갈 수도 있는 곳이다.",
        "사람이 쓴 글에도 슬롭은 있으므로, 이 결과로 누가 썼는지는 판단할 수 없다.",
        "",
    ]
    if not read_by_ai:
        out += ["AI를 사용하지 않고 기호와 반복 표현 등을 검사했다. 내용은 검사하지 않았다.", ""]
    if not findings:
        out += ["찾은 슬롭이 없다.", ""]
    if across:
        out += ["## 글 전체에 걸친 슬롭", ""]
        for number, f in across:
            out += _block(document, number, f)
    if single:
        out += ["## 위치별 슬롭", ""]
        page: object = None
        for number, f in single:
            if f.first.unit.page is not None and f.first.unit.page != page:
                page = f.first.unit.page
                out += [f"### {document.page_name(page)}", ""]
            out += _block(document, number, f)
    if document.warnings:
        out += ["## 검사하지 못한 부분", "", *(f"- {w}" for w in document.warnings), ""]
    used = dict.fromkeys(k for f in findings for k in (f.kind_id, *f.also))
    if used:
        out += ["## 슬롭 종류", "", *(f"- {k.name}: {k.meaning}" for k in KINDS.values() if k.id in used), ""]
    return "\n".join(out)


def data(document: Document, findings: list[Finding], provider: str | None) -> dict:
    across, single = numbered(findings)
    return {
        "document": document.name,
        "date": date.today().isoformat(),
        "words": document_words(document),
        "read_by_claude": provider == "claude",
        "ai_provider": provider,
        "warnings": list(document.warnings),
        "findings": [
            {
                "number": number,
                "kind": f.kind_id,
                "name": f.kind.name,
                "also": list(f.also),
                "level": f.kind.level.value,
                "sure": f.sure,
                "reason": f.reason,
                "places": [
                    {
                        "page": s.unit.page,
                        "where": s.unit.where,
                        "unit": s.unit.index,
                        "start": s.start,
                        "end": s.end,
                        "quote": s.quote,
                        "sentence": sentence_at(s.unit, s.start, s.end).quote,
                    }
                    for s in f.spans
                ],
            }
            for number, f in (*across, *single)
        ],
    }
