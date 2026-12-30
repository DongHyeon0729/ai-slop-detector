"""What counts as AI slop in slide design. This table is the only place that defines a rule."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    name: str  # Korean, shown to the user
    slop: str  # what the judge looks for
    fine: str  # what looks similar but is not slop
    weak: bool = False  # people do this too, so it proves little on its own


RULES = (
    Rule(
        "same-boxes",
        "똑같은 상자 나열",
        "Boxes, cards or panels of the same size and style in a row, stack or grid, each holding a short heading and "
        "a line or two of text. This is the default AI container for any list, whatever the content is.",
        "cells of a real table, nodes of a diagram whose connections carry meaning, photos, charts, screenshots",
    ),
    Rule(
        "same-layout",
        "여러 장에 같은 구성",
        "The content area copies the composition of several other slides in the deck, with the same blocks in the same "
        "places and the same inner structure, although the content is of a different kind.",
        "a shared title area, plain title and bullet slides, tables, matching section dividers, a deliberate series",
    ),
    Rule(
        "hollow-box",
        "속이 빈 상자",
        "A box, card, band or panel drawn much larger than what it holds, so most of its inside is empty.",
        "ordinary padding, frames around images and charts",
    ),
    Rule(
        "nested-box",
        "상자 속 상자",
        "Boxes placed inside another box or tinted panel when the outer frame adds no information.",
        "a diagram that shows real containment, such as a module inside a system",
    ),
    Rule(
        "header-bar",
        "색을 채운 제목 띠",
        "A box, table, chart or text group capped with a solid coloured bar that holds its heading.",
        "the header row of a real table, the title area of the deck template",
    ),
    Rule(
        "banner",
        "문장을 넣은 색 상자",
        "A coloured band or callout box that carries a summary, slogan, quote or takeaway above or below the main "
        "content.",
        "the title area of the deck template",
    ),
    Rule(
        "empty-diagram",
        "뜻 없는 화살표와 도식",
        "Block arrows, chevrons, timelines, cycles, funnels or connector lines around content that has no such order "
        "or relation, or that would read the same without them.",
        "arrows in a flowchart, architecture, timeline or data flow where the direction is information",
    ),
    Rule(
        "eyebrow",
        "제목 위 작은 글",
        "A small label or category line set just above the slide title, often coloured, capitalised or letter-spaced.",
        "a running header or chapter name in the corner of the template",
    ),
    Rule(
        "colour-strip",
        "장식용 색 줄",
        "A coloured strip along a full side of the slide or along one edge of a card, callout or quote, or a short "
        "accent bar beside, above or under a heading.",
        "a thin rule under the title or above the footer that the whole template shares",
    ),
    Rule(
        "filler-icon",
        "장식용 아이콘",
        "Icons or emoji beside headings or on top of cards, often in a tinted circle or square, that repeat what the "
        "text already says.",
        "icons that act as labels in a diagram, map, legend or user interface, and logos",
        weak=True,
    ),
    Rule(
        "badge",
        "장식용 번호와 꼬리표",
        "Numbers in circles or squares, pills, tags and chips that decorate headings or list items.",
        "numbers that another part of the slide refers to, page numbers",
        weak=True,
    ),
    Rule(
        "ornament",
        "뜻 없는 장식 도형",
        "Circles, blobs, waves, dots, grids, chevrons, corner shapes, rings, giant quotation marks or loose lines that "
        "fill space and say nothing.",
        "the logo or plain background of an organisation's template, playful hand-placed clip art",
    ),
    Rule(
        "effect",
        "빛과 그라데이션 효과",
        "Gradient fills, glows, glass panels, neon on dark, or soft shadows under every card.",
        "gradients that encode a value, a photo as background, old PowerPoint bevels and shadows",
        weak=True,
    ),
    Rule(
        "generic-image",
        "내용과 상관없는 그림",
        "An image that could sit on a slide about almost anything: AI-rendered scenes, floating 3D objects, stock "
        "photos of offices or handshakes, abstract technology pictures, garbled lettering inside a picture, or the "
        "same picture reused on slide after slide.",
        "photos, figures, plots and screenshots of the actual subject, logos of partners",
    ),
    Rule(
        "fake-screen",
        "흉내 낸 화면이나 차트",
        "A terminal, code editor, browser, phone or app window drawn from shapes to pass for a real capture, or a "
        "chart that shows only one or two values or invented round numbers and exists to fill a slot.",
        "real screenshots, plain code listings without a window, charts of real data",
    ),
    Rule(
        "big-text",
        "지나치게 키운 글자",
        "A number, word or phrase blown up far beyond the rest of the slide as a showpiece, such as a stat tile.",
        "titles on cover, section and closing slides",
    ),
    Rule(
        "colour-coding",
        "뜻 없는 색 구분",
        "Items of the same kind each given a different colour although the colour stands for nothing.",
        "chart legends, status colours, categories that keep their colour across the deck",
        weak=True,
    ),
    Rule(
        "over-emphasis",
        "지나친 강조",
        "Bold, coloured or highlighted fragments scattered through the text until nothing stands out.",
        "one or two emphasised terms, coloured headings in a consistent hierarchy",
        weak=True,
    ),
    Rule(
        "symbol",
        "기호 장식",
        "Typed arrows, check marks, stars, sparkles, middle dots or circled digits used as decoration in text.",
        "ordinary bullets and numbering, mathematical or code notation",
        weak=True,
    ),
    Rule(
        "void",
        "계획 없이 빈 공간",
        "Content that stops early or sits on one side and leaves a large blank area that looks unplanned, or tiny text "
        "floating in a large empty area.",
        "cover, section, quote and closing slides, margins around a figure, the free end of a bullet list",
    ),
    Rule(
        "misaligned",
        "어긋난 배치",
        "Edges that should line up but are slightly off, uneven gaps or sizes among items of the same kind, content "
        "that ignores the margin set by the title.",
        "deliberate asymmetry",
    ),
    Rule(
        "inconsistent",
        "제각각인 모양",
        "Things of the same kind drawn in different ways on this slide or compared with the other slides: font, text "
        "size, text colour, corner radius, box style, heading treatment.",
        "different things that look different",
    ),
    Rule(
        "collision",
        "넘치거나 겹친 요소",
        "Text that leaves its box, is cut off or runs into other things, or elements that overlap by accident.",
        "deliberate overlays such as labels on an image",
    ),
    Rule(
        "leftover",
        "지우지 않은 흔적",
        "A watermark or badge of an AI tool or stock site, unfilled placeholders, sample text, template labels.",
        "logos and credits that belong to the deck",
    ),
    Rule(
        "all-centred",
        "모두 가운데로 맞춘 글",
        "Body text centred in every box or a whole content slide set on the centre line.",
        "centred titles, table cells, diagram labels, cover and closing slides",
    ),
)

BY_ID = {rule.id: rule for rule in RULES}
