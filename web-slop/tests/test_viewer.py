import base64
import re
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from web_slop.model import Box, Level, Place, Report, Screen, Spot, Tile, View
from web_slop.rules import RULES
from web_slop.viewer import page

PIXEL = base64.b64decode("UklGRhoAAABXRUJQVlA4TA0AAAAvAAAAEAcQERGIiP4HAA==")


def spot(number, *boxes, screen=Screen.WIDE, level=Level.CLEAR, rule="gradient", what="보라색 배경"):
    places = tuple(Place(Box(*box)) for box in boxes)
    return Spot(number, screen, level, (rule,), what, "내용과 상관없는 색입니다.", places)


def report(folder: Path, spots, *, image=None, checked=True, left_out=0, page_checked=True) -> Report:
    (folder / "tiles").mkdir(parents=True, exist_ok=True)
    views = []
    for screen, width, height in ((Screen.WIDE, 1440, 2400), (Screen.PHONE, 390, 1200)):
        tiles = []
        for index, top in enumerate(range(0, height, 1200), 1):
            name = f"tiles/{screen}-{index:02d}.webp"
            (folder / name).write_bytes(PIXEL)
            tiles.append(Tile(image or name, top, 1200, checked))
        views.append(View(screen, width, height, left_out, tuple(tiles)))
    return Report("https://example.com", "예시", "2026-12-31 15:40", tuple(views), tuple(spots), page_checked)


SPOTS = [
    spot(1, rule="stock-palette"),
    spot(2, (100, 100, 700, 600), (100, 700, 700, 900)),
    spot(3, (150, 150, 300, 200), rule="eyebrow"),
    spot(4, (0, 1500, 1440, 2300), rule="eyebrow", level=Level.WEAK),
    spot(5, (100, 2000, 400, 2100), rule="faint-text", level=Level.MINOR),
    spot(6, (20, 300, 370, 500), screen=Screen.PHONE, rule="phone-break"),
]


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        chrome = playwright.chromium.launch(channel="chrome", headless=True)
        yield chrome
        chrome.close()


@pytest.fixture
def show(browser, tmp_path):
    tabs, errors = [], []

    def open_page(spots, width=1440, **options):
        target = tmp_path / "page.html"
        target.write_text(page(report(tmp_path, spots, **options), tmp_path))
        tab = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
        tab.on("pageerror", errors.append)
        tab.goto(target.as_uri())
        tabs.append(tab)
        return tab

    yield open_page
    for tab in tabs:
        tab.close()
    assert not errors


def numbers(tab, selector):
    return sorted(int(node.get_attribute("data-number")) for node in tab.locator(selector).all())


def lit(tab):
    """Numbers of the boxes a person can see."""
    return tab.eval_on_selector_all(
        ".stage .box",
        "boxes => boxes.filter((box) => getComputedStyle(box).opacity > 0.5).map((box) => +box.dataset.number).sort()",
    )


def test_clicking_a_note_lights_exactly_its_boxes(show):
    tab = show(SPOTS)
    assert lit(tab) == [2, 2, 3, 4]
    tab.click(".note[data-number='2']")
    assert lit(tab) == [2, 2]
    tab.click(".note[data-number='3']")
    assert lit(tab) == [3]
    tab.keyboard.press("Escape")
    assert lit(tab) == [2, 2, 3, 4]


def test_notes_follow_the_order_of_their_numbers(show):
    late_tag = [spot(1, (0, 0, 1440, 2300)), *(spot(n, (100, 80 * n, 900, 80 * n + 60)) for n in range(2, 9))]
    tab = show(late_tag)
    tops = "nodes => nodes.map((node) => [node.getBoundingClientRect().top, +node.dataset.number]).sort((a, b) => a[0] - b[0])"
    for chosen in (None, 6):
        if chosen:
            tab.click(f".sheet .note[data-number='{chosen}']")
        assert [number for _, number in tab.eval_on_selector_all(".sheet .note", tops)] == list(range(1, 9))


def test_clicking_a_box_lights_its_note(show):
    tab = show(SPOTS)
    tab.click(".box[data-number='3']")
    assert numbers(tab, ".sheet .note.on") == [3]


def test_stepping_goes_through_every_finding_of_both_views(show):
    tab = show(SPOTS)
    seen = []
    for _ in range(5):
        tab.keyboard.press("ArrowRight")
        seen += numbers(tab, ".sheet .note.on")
    assert seen == [1, 2, 3, 4, 6]
    assert tab.locator(".step span").inner_text() == "5 / 5"
    tab.click("#next")
    assert numbers(tab, ".sheet .note.on") == [1]
    tab.click("#previous")
    assert numbers(tab, ".sheet .note.on") == [6]


def test_filter_by_problem_and_minor_flaws(show):
    tab = show(SPOTS)
    assert numbers(tab, ".sheet .note") == [1, 2, 3, 4]
    assert tab.locator(".total").inner_text() == "AI 슬롭 5곳"
    tab.click(".problems [data-rule='eyebrow']")
    assert numbers(tab, ".sheet .note") == [3, 4]
    tab.click(".only")
    tab.click(".problems [data-rule='minor']")
    assert numbers(tab, ".sheet .note") == [5]
    tab.click(".problems [data-rule='phone-break']")
    assert numbers(tab, ".sheet .note") == [6]


def test_a_long_list_of_problems_unfolds(show):
    rules = [rule.id for rule in RULES][:12]
    tab = show([spot(n, (100, 100 * n, 700, 100 * n + 50), rule=rule) for n, rule in enumerate(rules, 1)])
    assert tab.locator(".problems [data-rule]").count() == 7
    tab.click(".problems >> text=5가지 더")
    tab.click(f".problems [data-rule='{rules[-1]}']")
    assert numbers(tab, ".sheet .note") == [12]


def test_view_switch_and_phone_width(show):
    tab = show(SPOTS)
    tab.click(".views [data-screen='phone']")
    assert numbers(tab, ".sheet .note") == [6]
    assert tab.locator(".stage").bounding_box()["width"] <= 390


def test_opens_the_view_that_has_findings(show):
    tab = show([SPOTS[-1]])
    assert numbers(tab, ".sheet .note") == [6]


def test_hiding_marks_leaves_the_bare_page(show):
    tab = show(SPOTS)
    tab.click(".note[data-number='3']")
    tab.click("#bare")
    visible = tab.eval_on_selector_all(
        ".stage .box, .stage .tag, .stage .layer",
        "nodes => nodes.filter((node) => getComputedStyle(node).opacity > 0).length",
    )
    assert visible == 0


@pytest.mark.parametrize("width", [1440, 390])
def test_tags_of_a_crowd_hide_neither_each_other_nor_the_small_things(show, width):
    crowd = [
        spot(n, (600 + 34 * (n % 5), 500 + 30 * (n // 5), 624 + 34 * (n % 5), 524 + 30 * (n // 5))) for n in range(10)
    ]
    tab = show(crowd, width)
    tab.wait_for_timeout(300)
    rects = "nodes => nodes.map((node) => node.getBoundingClientRect().toJSON())"
    tags = tab.eval_on_selector_all(".stage .tag", rects)
    boxes = tab.eval_on_selector_all(".stage .box", rects)

    def overlaps(a, b):
        return a["left"] < b["right"] and b["left"] < a["right"] and a["top"] < b["bottom"] and b["top"] < a["bottom"]

    assert len(tags) == 10
    assert not [(a, b) for i, a in enumerate(tags) for b in tags[i + 1 :] if overlaps(a, b)]
    assert not [(a, b) for a in tags for b in boxes if overlaps(a, b)]


def test_narrow_screen_shows_the_chosen_note(show):
    tab = show(SPOTS, 390)
    tab.click(".tag[data-number='3']")
    assert numbers(tab, ".card .note") == [3]
    assert tab.locator(".card").is_visible()
    assert tab.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_no_slop(show):
    tab = show([])
    assert tab.locator(".sheet .none").inner_text() == "AI 슬롭 없음"


def test_says_what_was_not_checked(show):
    tab = show([], checked=False, left_out=2400, page_checked=False)
    notices = tab.locator(".notices").inner_text()
    assert "컴퓨터: 0px부터 1,200px까지 검사하지 못했습니다." in notices
    assert "휴대폰: 아래 2,400px는 검사하지 않았습니다." in notices
    assert "페이지 전체 검사를 하지 못했습니다." in notices
    assert tab.locator(".sheet .none").inner_text() == "검사한 부분에 AI 슬롭 없음"


def test_finding_text_never_becomes_markup(show, tmp_path):
    attack = "</script><img src=x onerror=document.title='owned'><!--"
    tab = show([spot(1, (10, 10, 200, 200), what=attack)])
    assert attack not in (tmp_path / "page.html").read_text()
    assert attack in tab.locator(".sheet .note").inner_text()
    assert tab.title() == "예시 AI 슬롭"


@pytest.mark.parametrize(
    "image",
    ["../wide-01.webp", "tiles/wide-1.webp", "tiles/phone-01.webp", "tiles/wide-01.png", "tiles/wide-99.webp"],
)
def test_refuses_a_picture_outside_the_tiles(tmp_path, image):
    made = report(tmp_path, [], image=image)
    wide = made.views[0]
    only_wide = Report(made.address, made.title, made.created, (wide,), (), True)
    with pytest.raises(ValueError, match=re.escape(repr(image))):
        page(only_wide, tmp_path)


@pytest.mark.parametrize("linked", ["tiles/wide-01.webp", "tiles"])
def test_refuses_a_symlink(tmp_path, linked):
    made = report(tmp_path / "report", [])
    target = tmp_path / "report" / linked
    target.rename(tmp_path / "elsewhere")
    target.symlink_to(tmp_path / "elsewhere")
    with pytest.raises(ValueError):
        page(made, tmp_path / "report")
