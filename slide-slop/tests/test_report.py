from __future__ import annotations

from slide_slop.model import Box, Level, Report, Slide, Spot
from slide_slop.report import markdown

BOX = (Box(0.1, 0.2, 0.5, 0.75),)
SLIDES = tuple(Slide(number, f"slides/{number:03d}.png", number != 3) for number in (1, 2, 3))


def report(*spots: Spot, fonts: tuple[str, ...] = ()) -> str:
    return markdown(Report("발표.pptx", "2026-12-30 18:00", SLIDES, spots, fonts))


def test_every_spot_says_what_why_and_where() -> None:
    text = report(Spot(2, Level.CLEAR, ("same-boxes", "hollow-box"), "상자 3개", "짧은 글을 나눠 담았다.", BOX))
    assert "## 2쪽" in text
    assert "**상자 3개** (뚜렷함)" in text
    assert "똑같은 상자 나열, 속이 빈 상자. 짧은 글을 나눠 담았다." in text
    assert "가로 10%~50% 세로 20%~75%" in text


def test_the_table_counts_a_spot_under_every_rule_it_breaks() -> None:
    text = report(
        Spot(1, Level.CLEAR, ("same-boxes", "hollow-box"), "가", "나.", BOX),
        Spot(2, Level.WEAK, ("hollow-box",), "다", "라.", BOX),
    )
    assert "| 속이 빈 상자 | 2 | 1, 2쪽 |\n| 똑같은 상자 나열 | 1 | 1쪽 |" in text


def test_small_flaws_are_not_counted_as_slop() -> None:
    text = report(Spot(1, Level.MINOR, ("misaligned",), "표", "조금 어긋난다.", BOX))
    assert "AI 슬롭을 찾지 못했습니다. 작은 흠은 1곳입니다." in text
    assert "## 작은 흠" in text
    assert "- 1쪽 표: 조금 어긋난다." in text


def test_the_reader_learns_what_was_not_checked_as_drawn() -> None:
    text = report(fonts=("Aptos",))
    assert "검사하지 못한 슬라이드: 3쪽" in text
    assert "바꾼 글꼴: Aptos" in text
