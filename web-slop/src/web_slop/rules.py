"""What counts as AI slop in the UI and UX of a web page. This table is the only place that defines a rule."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Seen(StrEnum):
    PLACE = "place"  # a judge sees it on one slice of the page
    PAGE = "page"  # a judge sees it only on the page as a whole
    MEASURED = "measured"  # the browser measures it, no judge needed


@dataclass(frozen=True)
class Rule:
    id: str
    name: str  # Korean, shown to the user
    seen: Seen
    slop: str  # what the judge looks for
    fine: str  # what looks similar but is not slop
    weak: bool = False  # people do this too, so it proves little on its own


RULES = (
    # Sections that arrive as a kit
    Rule(
        "stock-hero",
        "판에 박힌 첫 화면",
        Seen.PLACE,
        "An opening made from the generator kit: a pill or small label, a big headline, one grey sentence and two "
        "buttons side by side, centred or beside a mock-up, or a flat vivid colour block with only a headline and a "
        "button. It could open a site about anything.",
        "an opening led by the actual product, photo, data, tool or content of this site, a plain page title",
    ),
    Rule(
        "same-cards",
        "똑같은 카드 나열",
        Seen.PLACE,
        "Three or more cards or tiles of the same size and style in a row or grid, each with a short heading and a "
        "line or two of text, often an icon on top. The default container for any list, whatever the content is.",
        "products, articles, photos, files or people that users browse and open, real tables, search results",
    ),
    Rule(
        "stock-section",
        "판에 박힌 구역",
        Seen.PLACE,
        "A section that generators add to every site: three numbered steps of how it works, three price cards with the "
        "middle one ringed as most popular, a question accordion nobody needs, a closing band that repeats the call "
        "to action, a bento grid of small promises.",
        "price tables with real plans to compare, questions with specific answers, steps of a real procedure",
    ),
    Rule(
        "stat-row",
        "큰 숫자 나열",
        Seen.PLACE,
        "A row of big numbers with small labels, on a landing page or as metric cards on top of a dashboard, usually "
        "round, unsourced or each with a small trend arrow.",
        "a number that users come to the page to read, measured data with its source, prices",
    ),
    Rule(
        "social-proof",
        "꾸며 낸 듯한 후기와 로고",
        Seen.PLACE,
        "Praise that looks invented: quote cards with initials or stock faces and five stars, a row of overlapping "
        "avatars with a round user count, a grey strip of logos or trust badges.",
        "reviews with a photo, date, link or detail that could be checked, logos of evident partners",
    ),
    Rule(
        "filler-panel",
        "쓸모없는 안내 구역",
        Seen.PLACE,
        "Interface that serves no task: tip or insight banners, welcome panels, getting-started checklists, helper "
        "sentences that describe the interface itself, empty charts, sidebar items or toolbars for show.",
        "status, warnings and instructions that the user needs at that moment",
    ),
    # Decoration
    Rule(
        "eyebrow",
        "제목 위 작은 글",
        Seen.PLACE,
        "A small label, pill or category line set just above a heading, often capitalised, letter-spaced, coloured, "
        "monospaced or led by a dot or short line.",
        "breadcrumbs, dates, authors and article categories that lead somewhere",
    ),
    Rule(
        "accent-word",
        "제목 속 일부만 강조",
        Seen.PLACE,
        "One word or phrase of a headline set apart by colour, gradient, italics, another typeface, underline or "
        "highlighter.",
        "a link inside a heading, a product name in its own logo style",
    ),
    Rule(
        "gradient",
        "그라데이션 효과",
        Seen.PLACE,
        "Gradient fills on text, buttons, cards, icons or section backgrounds that carry no meaning, most of all "
        "purple, indigo, blue or pink ones.",
        "a scale that encodes a value, a scrim that keeps text on a photo readable, an established brand gradient",
    ),
    Rule(
        "glow-glass",
        "빛 번짐과 유리 효과",
        Seen.PLACE,
        "Glows, coloured shadows, blurred blobs or spotlights behind content, neon on dark, frosted glass panels.",
        "a bar that blurs the content scrolling under it, glare in a photo",
    ),
    Rule(
        "accent-stripe",
        "장식용 색 줄",
        Seen.PLACE,
        "A coloured stripe along one edge of a card, quote or callout, or a short accent bar beside, above or under a "
        "heading.",
        "the mark of the selected tab or menu item, a severity colour in a list of alerts",
    ),
    Rule(
        "filler-icon",
        "장식용 아이콘",
        Seen.PLACE,
        "Icons or emoji that repeat what the text beside them already says, often one per card in a tinted square or "
        "circle, or sparkles that stand for AI.",
        "icons that are the button, familiar interface icons, logos, icons that tell kinds of items apart",
        weak=True,
    ),
    Rule(
        "badge",
        "장식용 꼬리표와 알약 모양",
        Seen.PLACE,
        "Pills, chips, tags and status dots that decorate headings, cards or rows without stating anything the user "
        "needs, such as a pulsing dot beside a phrase like available now.",
        "filters, removable tags, statuses that differ from row to row, counts of unread items",
        weak=True,
    ),
    Rule(
        "numbering",
        "뜻 없는 번호",
        Seen.PLACE,
        "Numbers such as 01, 02, 03 on sections, features or cards that have no order.",
        "steps, rankings, references, dates",
    ),
    Rule(
        "label-style",
        "기계 느낌을 낸 작은 글자",
        Seen.PLACE,
        "Small labels dressed up as technical or editorial: monospace or spaced capitals for ordinary words, details "
        "strung together with middle dots or slashes, arrows added to links and buttons, invented codes, versions or "
        "coordinates.",
        "code, terminal commands, tabular figures, identifiers that users look up",
        weak=True,
    ),
    Rule(
        "ornament",
        "뜻 없는 장식 무늬",
        Seen.PLACE,
        "Grids, dots, noise, rings, waves, floating shapes, corner marks or loose lines behind or around content that "
        "say nothing.",
        "maps, blueprints and canvases that need a grid, thin rules that separate content",
    ),
    Rule(
        "fake-screen",
        "흉내 낸 화면",
        Seen.PLACE,
        "A terminal, code window, browser, phone, chat or dashboard drawn from shapes to pass for a real product "
        "screen, often with three window dots, a tilt or invented data.",
        "real screenshots and videos, working demos, plain code samples that can be copied",
    ),
    Rule(
        "generic-image",
        "내용과 상관없는 그림",
        Seen.PLACE,
        "A picture that could sit on any site: AI-rendered scenes, floating 3D objects, abstract technology art, stock "
        "offices and handshakes, pictures assembled from simple shapes.",
        "photos of the actual product, place, people or work, drawings in the site's own hand",
    ),
    # Structure of a place
    Rule(
        "nested-box",
        "상자 속 상자",
        Seen.PLACE,
        "Boxes inside boxes where the outer or inner frame adds no information.",
        "inputs inside a form panel, windows and dialogs, real containment",
    ),
    Rule(
        "void",
        "계획 없이 빈 공간",
        Seen.PLACE,
        "A large blank area that looks unplanned: a section far taller than its content, one column that ends long "
        "before the other, a box mostly empty.",
        "even margins, breathing room around a headline or picture, the short last row of a list",
    ),
    Rule(
        "hierarchy",
        "우선순위가 없는 화면",
        Seen.PLACE,
        "Nothing leads the eye: everything has the same size and weight, several buttons compete for the same step, "
        "or the same action is offered twice in one view.",
        "dense tables, indexes and directories meant for scanning",
        weak=True,
    ),
    Rule(
        "oversized",
        "지나치게 큰 글자",
        Seen.PLACE,
        "A long headline or a number blown up until it fills the view and pushes the content away.",
        "a short title or logo set large on purpose",
        weak=True,
    ),
    Rule(
        "all-centred",
        "모두 가운데로 맞춘 글",
        Seen.PLACE,
        "Paragraphs, lists and cards all centred, section after section.",
        "a centred title, button, dialog, empty state or sign-in form",
        weak=True,
    ),
    Rule(
        "faint-text",
        "흐릿하거나 너무 작은 글자",
        Seen.PLACE,
        "Text that people need, set in pale grey, in low contrast on a coloured or dark ground, or in tiny type.",
        "disabled controls, placeholders, legal lines in a footer",
        weak=True,
    ),
    Rule(
        "misaligned",
        "어긋난 배치",
        Seen.PLACE,
        "Edges that should line up but are slightly off, uneven gaps or sizes among equal items, buttons of "
        "neighbouring cards at different heights.",
        "deliberate asymmetry, ragged text edges",
    ),
    Rule(
        "inconsistent",
        "제각각인 모양",
        Seen.PLACE,
        "Things of the same kind drawn in different ways: buttons, corner radius, icon sets, link styles, spacing.",
        "a primary and a secondary button, different things that look different",
    ),
    Rule(
        "collision",
        "넘치거나 겹친 요소",
        Seen.PLACE,
        "Text cut off, spilling out of its box or running into other things, elements that overlap by accident, a "
        "word broken onto a line of its own in a button or label.",
        "deliberate overlays, carousels cut at the edge, long text shortened in a list",
    ),
    Rule(
        "leftover",
        "지우지 않은 흔적",
        Seen.PLACE,
        "The badge of an AI page builder such as Lovable, Bolt, Base44 or v0, unfilled placeholders, sample names and "
        "sample text.",
        "the credit of a company that built or hosts the site, consent banners",
    ),
    # The page as a whole
    Rule(
        "stock-palette",
        "판에 박힌 배색",
        Seen.PAGE,
        "The colour scheme is one that generators fall back on: purple or indigo accents on white or near-black, warm "
        "cream with a serif and a terracotta accent, near-black with one acid green or orange accent, navy or slate "
        "with a bright blue, one hue for everything.",
        "colours that come from the brand, subject or content, plain black text on white with ordinary links",
    ),
    Rule(
        "stock-type",
        "판에 박힌 글꼴",
        Seen.PAGE,
        "The typefaces are the ones generators pick: Inter or Geist for everything, Space Grotesk, Instrument Serif, "
        "Fraunces or Playfair as the only idea, a serif italic for accents, a monospace for labels.",
        "system fonts in a tool or document, a typeface of the brand, typefaces for the language of the page",
        weak=True,
    ),
    Rule(
        "same-section",
        "똑같은 구역의 반복",
        Seen.PAGE,
        "Section after section has the same skeleton, such as a label, heading, grey sentence and a grid, or the page "
        "runs through the stock order of opening, logos, features, steps, reviews, prices, questions, closing call.",
        "lists of articles, products or settings, documents with uniform headings",
    ),
    Rule(
        "same-surface",
        "모든 상자에 같은 테두리와 그림자",
        Seen.PAGE,
        "Every surface wears the same rounded corners, hairline border, padding and soft shadow, whatever its role.",
        "one card style for one kind of item",
        weak=True,
    ),
    Rule(
        "motion",
        "의미 없는 움직임",
        Seen.PAGE,
        "Motion that answers nothing the user did: blocks that fade or slide in one after another on scroll, cards "
        "that lift on hover, endless pulses, floats, marquees, typing or counting effects.",
        "feedback to an action, loading, video, a carousel the user controls",
    ),
    Rule(
        "phone-break",
        "휴대폰에서 깨진 화면",
        Seen.PAGE,
        "On the phone view the layout was not thought through: columns squeezed until words break, text or controls "
        "cut off or overlapping, huge gaps, a menu that disappeared or fills the screen, tables that spill out.",
        "a long page, stacked columns, a menu button",
    ),
    # Measured in the browser
    Rule(
        "dead-control",
        "눌러도 반응이 없는 버튼",
        Seen.MEASURED,
        "A link or button that leads nowhere and does nothing.",
        "disabled controls",
    ),
    Rule(
        "missing-content",
        "빠지거나 보이지 않는 내용",
        Seen.MEASURED,
        "A picture that did not load, or text that stays invisible.",
        "content that opens on demand",
    ),
    Rule(
        "phone-overflow",
        "휴대폰 화면 밖으로 넘친 요소",
        Seen.MEASURED,
        "An element wider than the phone, so the whole page scrolls sideways.",
        "strips that scroll on their own",
    ),
)

BY_ID = {rule.id: rule for rule in RULES}
