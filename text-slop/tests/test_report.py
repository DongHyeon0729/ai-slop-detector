from html import unescape

import pytest
from markdown_it import MarkdownIt

from text_slop.document import Role, locate
from text_slop.finding import Finding
from text_slop.report import data, markdown


def finding(document, kind, *places, grade=2, reason="이유이다.", also=()):
    return Finding(kind, tuple(locate(document.units[i], q) for i, q in places), reason, "reader", grade, also)


def slides(make, *texts):
    return make(*[(t, Role.BODY, n) for n, t in enumerate(texts, 1)], page_word="슬라이드")


def test_a_finding_shows_its_sentence_with_the_part_in_bold(make):
    document = slides(make, "앞 문장이다. 우리는 혁신적인 결과를 얻었다. 뒷문장이다.")

    text = markdown(document, [finding(document, "inflated", (0, "혁신적인 결과"), also=("empty",))], True)

    assert "### 슬라이드 1" in text
    assert "**1. 과장, 알맹이 없는 말** · 1번째 문단" in text
    assert "> 우리는 **혁신적인 결과를** 얻었다." in text


def test_findings_across_pages_come_first_and_symbols_last_among_them(make):
    document = slides(make, "가·나는 빠르다", "가·나는 빠르다", "혁신이다")
    findings = [
        finding(document, "symbol", (0, "가·나는"), (1, "가·나는"), reason="가운뎃점(·) 2개"),
        finding(document, "repeat", (0, "나는 빠르다"), (1, "나는 빠르다"), grade=1),
        finding(document, "inflated", (2, "혁신이다")),
    ]

    text = markdown(document, findings, True)

    order = [
        "글 전체에 걸친 슬롭",
        "1. 같은 말 반복** (의심) · 2곳",
        "2. 키보드로 입력하기 어려운 기호",
        "위치별 슬롭",
        "3. 과장",
    ]
    assert [text.index(x) for x in order] == sorted(text.index(x) for x in order)
    assert "- 슬라이드 2: “가·나는”" in text


def test_pages_are_named_the_korean_way(make):
    document = make(("혁신이다", Role.BODY, 3), ("혁신이다", Role.BODY, 4), page_word="쪽")
    findings = [
        finding(document, "repeat", (0, "혁신이다"), (1, "혁신이다")),
        finding(document, "vague", (0, "혁신이다")),
    ]

    text = markdown(document, findings, True)

    assert "- 3쪽, 1번째 문단: 혁신이다" in text
    assert "### 3쪽" in text


def test_text_that_looks_like_markup_is_shown_as_it_is(make):
    document = slides(make, "값은 *별표*와 `코드`이고 1~2배, 3~4배이다")

    text = markdown(document, [finding(document, "vague", (0, document.units[0].text))], True)

    assert r"> 값은 \*별표\*와 \`코드\`이고 1\~2배, 3\~4배이다" in text


def test_data_points_at_the_exact_characters(make):
    document = slides(make, "앞 문장이다. 혁신적인 결과를 얻었다.")

    (row,) = data(document, [finding(document, "inflated", (0, "혁신적인 결과"))], "claude")["findings"]

    (place,) = row["places"]
    assert document.units[0].text[place["start"] : place["end"]] == place["quote"] == "혁신적인 결과"
    assert (place["page"], place["sentence"]) == (1, "혁신적인 결과를 얻었다.")


def test_what_was_not_examined_is_said(make):
    document = make("평범한 문장이다.")

    text = markdown(document, [], False)

    assert "찾은 슬롭이 없다." in text
    assert "내용은 검사하지 않았다" in text


@pytest.mark.parametrize("text", ["# 혁신이다", "- 혁신이다", "1. 혁신이다", "> 혁신이다"])
def test_a_quote_cannot_start_a_heading_or_a_list(make, text):
    document = make(text)

    report = markdown(document, [finding(document, "vague", (0, text))], True)

    inside = MarkdownIt().render(report).split("<blockquote>")[1].split("</blockquote>")[0]
    assert unescape(inside).strip() == f"<p>{text}</p>"
