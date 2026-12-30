"""Write a report as Korean Markdown."""

from __future__ import annotations

from collections import defaultdict

from slide_slop.model import SLOP, Box, Level, Report, Spot
from slide_slop.rules import BY_ID

LEVEL_NAMES = {Level.CLEAR: "뚜렷함", Level.WEAK: "약함", Level.MINOR: "작은 흠"}
FONT_NOTICE = (
    "이 Mac에 없는 글꼴은 비슷한 글꼴로 바꿔서 검사했습니다. 원래 모양으로 검사하려면 PDF를 사용하세요. 바꾼 글꼴:"
)


def markdown(report: Report) -> str:
    slop = report.slop
    minor = [spot for spot in report.spots if spot.level is Level.MINOR]
    lines = [f"# {report.deck} 디자인 슬롭 보고서", "", headline(report), ""]
    lines += [f"검사한 때: {report.created}, 슬라이드 {len(report.slides)}장", ""]
    if skipped := [slide.number for slide in report.slides if not slide.checked]:
        lines += [f"**검사하지 못한 슬라이드: {_numbers(skipped)}.** 다시 실행하세요.", ""]
    if report.replaced_fonts:
        lines += [f"{FONT_NOTICE} {', '.join(report.replaced_fonts)}", ""]
    if slop:
        lines += ["## 문제별 슬라이드", "", "| 문제 | 곳 | 슬라이드 |", "| --- | --- | --- |"]
        places = defaultdict(list)
        for spot in slop:
            for rule in spot.rules:
                places[rule].append(spot.slide)
        for rule, slides in sorted(places.items(), key=lambda item: -len(item[1])):
            lines.append(f"| {BY_ID[rule].name} | {len(slides)} | {_numbers(slides)} |")
        lines.append("")
    lines += _by_slide(slop)
    if minor:
        lines += ["## 작은 흠", "", "AI 느낌은 거의 없지만 다듬으면 좋은 곳입니다.", ""]
        lines += [f"- {spot.slide}쪽 {spot.what}: {spot.why} {_place(spot.boxes)}" for spot in minor] + [""]
    return "\n".join(lines)


def headline(report: Report) -> str:
    counts = {level: sum(spot.level is level for spot in report.spots) for level in Level}
    if not report.slop:
        found = "AI 슬롭을 찾지 못했습니다."
    else:
        each = ", ".join(f"{LEVEL_NAMES[level]} {counts[level]}곳" for level in SLOP if counts[level])
        found = f"AI 슬롭 {len(report.slop)}곳을 찾았습니다({each})."
    return found + (f" 작은 흠은 {counts[Level.MINOR]}곳입니다." if counts[Level.MINOR] else "")


def _by_slide(spots: list[Spot]) -> list[str]:
    lines: list[str] = []
    slide = 0
    for spot in spots:
        if spot.slide != slide:
            slide, number = spot.slide, 0
            lines += [f"## {slide}쪽", ""]
        number += 1
        names = ", ".join(BY_ID[rule].name for rule in spot.rules)
        lines += [
            f"{number}. **{spot.what}** ({LEVEL_NAMES[spot.level]})",
            f"   - 문제: {names}. {spot.why}",
            f"   - {_place(spot.boxes)}",
            "",
        ]
    return lines


def _place(boxes: tuple[Box, ...]) -> str:
    """Where to look, in percent of the slide from its top left corner."""
    spans = [f"가로 {b.left:.0%}~{b.right:.0%} 세로 {b.top:.0%}~{b.bottom:.0%}" for b in boxes]
    return f"위치: {', '.join(spans)}"


def _numbers(slides: list[int]) -> str:
    return ", ".join(str(number) for number in sorted(set(slides))) + "쪽"
