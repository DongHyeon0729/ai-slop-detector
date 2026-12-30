"""What can be found by looking for characters, phrases and counts. Thresholds come from text written before ChatGPT."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .document import Document, Role, Span, Unit
from .finding import Finding, in_order
from .language import document_words, is_korean, sentence_at


@dataclass(frozen=True)
class _Symbol:
    name: str
    marks: str  # regular expression for one mark
    common: float = 0.0  # occurrences per 1,000 words that human prose reaches (95th percentile)


# Spaced en dashes are left out: PowerPoint and Word make them from a typed hyphen, and human decks are full of them.
_SYMBOLS = (
    _Symbol("가운뎃점(·)", r"[·ㆍ・∙⋅‧•]", common=24.0),
    _Symbol("화살표(→)", r"[←-⇿➔-➾⬅-⬇]"),
    _Symbol("긴 줄표(—)", r"[—―]"),
    _Symbol("원 번호(①)", r"[①-⓿❶-➓㉠-㉿㈀-㈞]"),
    _Symbol("참고표(※)", r"※"),
    _Symbol("체크 표시(✓)", r"[✓✔✅☑✗✘❌❎]"),
    _Symbol("이모지", r"[\U0001F300-\U0001FAFF☀-☄☎⚠⚡⚙✨❗❓⭐]"),
)
_WORD = re.compile(r"[^\W_]")
# 3·1, a·b, n → ∞, f: X → Y: a formula or a date, not prose.
_FORMULA = re.compile(r"(?:^|[^\w])\w\s?$"), re.compile(r"^\s?[\w∞](?:$|[^\w])")
_MATHS = re.compile(r"[∈∉∀∃∑∏∫≡≔⊕⊗⟨⟩∞∂∇√]")


def _in_formula(text: str, at: int, end: int) -> bool:
    before, after = _FORMULA
    return bool(before.search(text[:at]) and after.search(text[end:])) or bool(_MATHS.search(text))


def _symbols(document: Document) -> list[Finding]:
    out = []
    slides = document.page_word == "슬라이드"
    units = [u for u in document.judged if _WORD.search(u.text) and is_korean(u.text)]
    total = max(1, document_words(document))
    for symbol in _SYMBOLS:
        spans = [
            _around(u, m.start(), m.end())
            for u in units
            for m in re.finditer(symbol.marks, u.text)
            if not _is_bullet(u.text, m) and not _in_formula(u.text, m.start(), m.end())
        ]
        if spans:
            sure = slides or 1000 * len(spans) / total > symbol.common
            out.append(Finding("symbol", in_order(spans), f"{symbol.name} {len(spans)}개", "rule", 2 if sure else 1))
    return out


def _is_bullet(text: str, mark: re.Match[str]) -> bool:
    return mark[0] in "·ㆍ・∙⋅‧•✓✔✅☑" and not text[text.rfind("\n", 0, mark.start()) + 1 : mark.start()].strip()


def _around(unit: Unit, start: int, end: int) -> Span:
    """The mark with the words it touches, so that the place can be found with a search."""
    left = re.search(r"\S*\s?$", unit.text[:start])
    right = re.match(r"\s?\S*", unit.text[end:])
    return Span(unit, left.start(), end + right.end())


@dataclass(frozen=True)
class _Phrase:
    reason: str
    pattern: re.Pattern[str]
    opening: bool = False  # only counts in the first lines of the document


def _p(reason: str, pattern: str, opening: bool = False) -> _Phrase:
    return _Phrase(reason, re.compile(pattern, re.IGNORECASE | re.MULTILINE), opening)


_LEFTOVERS = (
    _p(
        "AI가 자신을 소개하는 말이 남아 있다.",
        r"\bas an? (?:AI|artificial intelligence)(?: language)? (?:model|assistant)\b|(?:AI|인공지능)(?: 언어)? ?모델로서",
    ),
    _p(
        "AI가 대답을 시작하는 말이 남아 있다.",
        r"^(?:certainly|sure|absolutely|of course)[!,.] (?:here|i|below)\b.*|^물론(?:입니다|이죠|이지요)[!.,].*|^네, (?:알겠습니다|요청하신).*",
        opening=True,
    ),
    _p(
        "AI가 결과를 건네는 말이 남아 있다.",
        r"\bhere(?:'s| is) (?:the|a|your) (?:revised|updated|improved|polished|rewritten|refined)\b[^.\n]*"
        r"|(?:다음은|아래는) (?:요청하신|수정한|다듬은|보완한|개선한)[^.\n]*입니다",
    ),
    _p(
        "AI가 대답을 끝맺는 말이 남아 있다.",
        r"\bI hope this helps\b|\blet me know if you(?:'d| would) like (?:me|any|to)\b[^.\n]*|\bwould you like me to\b[^.\n]*"
        r"|(?:원하시면|필요하시면)[^.\n]{0,40}(?:드리겠습니다|드릴게요|드릴 수 있습니다)|추가로 (?:궁금한|필요한) (?:점|내용|부분)이 있으시면[^.\n]*",
    ),
    _p(
        "AI가 학습 시점을 밝히는 말이 남아 있다.",
        r"\bas of my last (?:knowledge |training )?update\b|\bmy knowledge cut-?off\b",
    ),
    _p(
        "AI 도구가 붙인 표시가 남아 있다.",
        r"oaicite|contentReference|\bturn\d+(?:search|view|news|image|file|academia)\d+\b|【\d+[†:][^】]*】|utm_source=(?:chatgpt\.com|openai|copilot\.com|perplexity)",
    ),
    _p(
        "채우지 않은 빈칸이 남아 있다.",
        r"\[[^\[\]\n]{1,20}(?:기입|기재|입력|작성|삽입|명시)\]"
        r"|\[(?:이름|성명|날짜|연락처|이메일|회사명|기관명|학교명|부서명|담당자|담당자명|제목|링크|주소|금액|수치|출처)\]"
        r"|\[(?:YYYY|20XX)[^\[\]\n]{0,10}\]|\[(?:your|insert|add|enter)\b[^\[\]\n]{1,40}\]|\blorem ipsum\b",
    ),
)


def _leftovers(document: Document) -> list[Finding]:
    out = []
    opening = {u.index for u in document.judged[:3]}
    for phrase in _LEFTOVERS:
        spans = tuple(
            Span(u, m.start(), m.end())
            for u in document.judged
            if not phrase.opening or u.index in opening
            for m in phrase.pattern.finditer(u.text)
        )
        if spans:
            out.append(Finding("leftover", spans, phrase.reason, "rule", 3))
    return out


_CONTRAST = re.compile(r"(?:[이가]|은|는|게|만이?)\s?아니라(?=[\s,])|[이가]\s아닌\s")


def _contrast(document: Document) -> list[Finding]:
    """English is left to the reader: counting did not separate human from AI news there."""
    spans = [sentence_at(u, m.start(), m.end()) for u in document.judged for m in _CONTRAST.finditer(u.text)]
    spans = in_order(spans)
    rate = 1000 * len(spans) / max(1, document_words(document))
    if len(spans) < 3 or rate < 3.5:
        return []
    reason = f"'A가 아니라 B' 꼴의 문장이 {len(spans)}개로, 1,000단어에 {rate:.0f}개다."
    return [Finding("contrast", spans, reason, "count", 2)]


_ITEM = r"[가-힣A-Za-z0-9 ]{2,20}"
_LIST = re.compile(rf"{_ITEM}(?:(?:, |·){_ITEM})+")


def _triads(document: Document) -> list[Finding]:
    lists = [
        (Span(u, m.start(), m.end()), len(re.split(r", |·", m[0])))
        for u in document.judged
        if u.role is not Role.CELL
        for m in _LIST.finditer(u.text)
    ]
    triads = tuple(s for s, n in lists if n == 3)
    if len(lists) < 8 or len(triads) * 2 < len(lists):
        return []
    return [Finding("triad", triads, f"나열 {len(lists)}개 가운데 {len(triads)}개가 정확히 세 개씩이다.", "count")]


def by_rule(document: Document) -> list[Finding]:
    return [*_symbols(document), *_leftovers(document), *_contrast(document), *_triads(document)]
