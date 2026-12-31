"""Write a report as Korean Markdown."""

from __future__ import annotations

from collections import defaultdict

from web_slop.model import SLOP, Level, Report, Screen, Spot
from web_slop.rules import BY_ID

LEVEL_NAMES = {Level.CLEAR: "뚜렷함", Level.WEAK: "약함", Level.MINOR: "작은 흠"}
SCREEN_NAMES = {Screen.WIDE: "컴퓨터", Screen.PHONE: "휴대폰"}
SELECTORS = 6  # shown for one spot


def markdown(report: Report) -> str:
    slop = report.slop
    minor = [spot for spot in report.spots if spot.level is Level.MINOR]
    lines = [f"# {_plain(report.title) or report.address} 화면 슬롭 보고서", "", headline(report), ""]
    lines += [f"- 주소: {report.address}", f"- 검사한 때: {report.created}"]
    lines += [f"- {notice}" for notice in notices(report)] + [""]
    if slop:
        lines += ["## 문제별 번호", "", "| 문제 | 곳 | 번호 |", "| --- | --- | --- |"]
        numbers = defaultdict(list)
        for spot in slop:
            for rule in spot.rules:
                numbers[rule].append(str(spot.number))
        for rule, found in sorted(numbers.items(), key=lambda item: -len(item[1])):
            lines.append(f"| {BY_ID[rule].name} | {len(found)} | {', '.join(found)} |")
        lines.append("")
    whole = [spot for spot in slop if not spot.places]
    parts = [("화면 전체", whole)]
    parts += [
        (f"{name} 화면", [s for s in slop if s.places and s.screen is screen]) for screen, name in SCREEN_NAMES.items()
    ]
    parts.append(("작은 흠", minor))
    for name, spots in parts:
        if spots:
            lines += [f"## {name}", ""]
            for spot in spots:
                lines += _spot(spot)
    return "\n".join(lines)


def headline(report: Report) -> str:
    counts = {level: sum(spot.level is level for spot in report.spots) for level in Level}
    if not report.slop:
        found = "AI 슬롭을 찾지 못했습니다."
    else:
        each = ", ".join(f"{LEVEL_NAMES[level]} {counts[level]}곳" for level in SLOP if counts[level])
        found = f"AI 슬롭 {len(report.slop)}곳을 찾았습니다({each})."
    return found + (f" 작은 흠은 {counts[Level.MINOR]}곳입니다." if counts[Level.MINOR] else "")


def notices(report: Report) -> list[str]:
    """What this check did not cover."""
    found = []
    for view in report.views:
        name = SCREEN_NAMES[view.screen]
        if missed := [tile for tile in view.tiles if not tile.checked]:
            spans = ", ".join(f"{tile.top:,}~{tile.top + tile.height:,}px" for tile in missed)
            found.append(f"**검사하지 못한 {name} 화면: {spans}.** 다시 실행하세요.")
        if view.left_out:
            found.append(
                f"{name} 화면은 위에서 {view.height:,}px까지만 검사했습니다. 아래 {view.left_out:,}px은 뺐습니다. "
                "끝까지 검사하려면 --all을 붙이세요."
            )
    if not report.page_checked:
        found.append("**배색, 글꼴, 반복 구성, 움직임은 검사하지 못했습니다.** 다시 실행하세요.")
    return found


def _spot(spot: Spot) -> list[str]:
    names = ", ".join(BY_ID[rule].name for rule in spot.rules)
    lines = [
        f"{spot.number}. **{_plain(spot.what)}** ({LEVEL_NAMES[spot.level]})",
        f"   - 문제: {names}. {_plain(spot.why)}",
    ]
    if spot.places:
        first = spot.places[0].box
        found = [f"`{place.selector}`" for place in spot.places if place.selector]
        rest = f" 외 {len(found) - SELECTORS}곳" if len(found) > SELECTORS else ""
        selectors = f", 요소 {', '.join(found[:SELECTORS])}{rest}" if found else ""
        lines.append(f"   - 위치: 위에서 {first.top:,}px, 왼쪽에서 {first.left:,}px{selectors}")
    return [*lines, ""]


def _plain(text: str) -> str:
    """A page or an answer may carry line breaks and marks that would change the layout of the report."""
    return " ".join(text.split()).replace("<", "&lt;").replace("*", "\\*").replace("`", "'")
