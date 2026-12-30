import pymupdf
import pytest
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Pt

from text_slop.extract import read_document

WIDTH, HEIGHT = 960, 540
NAMES = ("Alpha", "Beta", "Gamma")
EXPECTED = [f"{name} {part}" for name in NAMES for part in ("heading", "first line", "second line")]


def card_boxes():
    """Three columns: each a heading above two body lines, with a wider gap between columns than inside."""
    for column, name in enumerate(NAMES):
        x = 60 + column * 290
        frame = (x, 150, x + 260, 400)
        texts = [
            (f"{name} heading", x + 10, 165),
            (f"{name} first line", x + 10, 215),
            (f"{name} second line", x + 10, 265),
        ]
        yield frame, texts


def new_slide():
    deck = Presentation()
    deck.slide_width, deck.slide_height = Pt(WIDTH), Pt(HEIGHT)
    return deck, deck.slides.add_slide(deck.slide_layouts[6])


def textbox(shapes, text, x, y, width=240, height=30):
    shapes.add_textbox(Pt(x), Pt(y), Pt(width), Pt(height)).text_frame.text = text


def rectangle(shapes, x0, y0, x1, y1):
    return shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Pt(x0), Pt(y0), Pt(x1 - x0), Pt(y1 - y0))


def read(deck, tmp_path):
    path = tmp_path / "deck.pptx"
    deck.save(path)
    return read_document(path).units


def assert_three_cards(units):
    assert [u.text for u in units] == EXPECTED
    groups = [u.group for u in units]
    assert [len(set(groups[i : i + 3])) for i in (0, 3, 6)] == [1, 1, 1]
    assert len(set(groups)) == 3


@pytest.mark.parametrize("background", [True, False])
def test_pptx_cards_are_read_one_at_a_time(tmp_path, background):
    deck, slide = new_slide()
    for frame, texts in card_boxes():
        if background:
            rectangle(slide.shapes, *frame)
        for text in texts:
            textbox(slide.shapes, *text)
    units = read(deck, tmp_path)
    assert_three_cards(units)
    if background:
        assert units[1].where == '상자 "Alpha heading"'


def test_pptx_group_shapes_are_cards(tmp_path):
    deck, slide = new_slide()
    for _, texts in card_boxes():
        group = slide.shapes.add_group_shape()
        for text in texts:
            textbox(group.shapes, *text)
    assert_three_cards(read(deck, tmp_path))


def test_pptx_nested_card_keeps_its_own_group(tmp_path):
    deck, slide = new_slide()
    rectangle(slide.shapes, 60, 100, 460, 480)
    textbox(slide.shapes, "Outer heading", 80, 120)
    rectangle(slide.shapes, 80, 200, 440, 400)
    textbox(slide.shapes, "Inner heading", 100, 220)
    textbox(slide.shapes, "Inner body", 100, 290)
    textbox(slide.shapes, "Outer footnote", 80, 430)
    textbox(slide.shapes, "Beside the card", 600, 120)
    units = read(deck, tmp_path)
    by_text = {u.text: u.group for u in units}
    assert [u.text for u in units if u.text != "Beside the card"] == [
        "Outer heading",
        "Inner heading",
        "Inner body",
        "Outer footnote",
    ]
    assert by_text["Inner heading"] == by_text["Inner body"] != by_text["Outer heading"]
    assert by_text["Outer heading"] == by_text["Outer footnote"]
    assert by_text["Beside the card"] not in (by_text["Inner body"], by_text["Outer heading"])


def test_pptx_loose_grid_is_read_row_by_row(tmp_path):
    deck, slide = new_slide()
    for row in range(3):
        for column in range(3):
            textbox(slide.shapes, f"r{row} c{column}", 60 + column * 250, 100 + row * 100, width=220)
    units = read(deck, tmp_path)
    assert [u.text for u in units] == [f"r{row} c{column}" for row in range(3) for column in range(3)]
    assert len({u.group for u in units}) == 9


@pytest.mark.parametrize("background", [True, False])
def test_pdf_cards_are_read_one_at_a_time(tmp_path, background):
    document = pymupdf.open()
    page = document.new_page(width=WIDTH, height=HEIGHT)
    for frame, texts in card_boxes():
        if background:
            page.draw_rect(pymupdf.Rect(frame), fill=(0.9, 0.9, 0.95))
        for text, x, y in texts:
            page.insert_text((x, y + 20), text, fontsize=16)
    path = tmp_path / "deck.pdf"
    document.save(path)
    assert_three_cards(read_document(path).units)
