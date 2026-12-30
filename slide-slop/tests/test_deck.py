from __future__ import annotations

import shutil
import zipfile
from collections.abc import Callable
from pathlib import Path

import pymupdf
import pytest
from pptx import Presentation
from pptx.util import Inches, Pt

from slide_slop import deck, fonts
from slide_slop.deck import DeckError


@pytest.mark.parametrize("size", [(1280, 720), (960, 720), (540, 960)])
def test_every_slide_becomes_a_picture_of_the_same_scale(make_pdf: Callable[..., Path], size: tuple[int, int]) -> None:
    pictures, replaced = deck.slides(make_pdf(pages=2, size=size))
    assert [max(picture.width, picture.height) for picture in pictures] == [1600, 1600]
    assert pictures[0].width / pictures[0].height == pytest.approx(size[0] / size[1], abs=0.01)
    assert replaced == []


@pytest.mark.parametrize(("pages", "size"), [(1, (1280, 720)), (1, (540, 960)), (7, (540, 960)), (90, (960, 720))])
def test_the_overview_shows_all_slides_on_one_readable_sheet(
    make_pdf: Callable[..., Path], pages: int, size: tuple[int, int]
) -> None:
    sheet = deck.overview(deck.slides(make_pdf(pages=pages, size=size))[0])
    assert max(sheet.width, sheet.height) <= 1900
    assert sheet.width * sheet.height > pages * 150 * 150


def test_a_slide_that_is_only_a_picture_is_drawn(tmp_path: Path, make_pdf: Callable[..., Path]) -> None:
    picture = deck.slides(make_pdf())[0][0]
    with pymupdf.open() as document:
        page = document.new_page(width=1280, height=720)
        page.insert_image(page.rect, stream=picture.png)
        document.save(tmp_path / "scan.pdf")
    pixels = pymupdf.Pixmap(deck.slides(tmp_path / "scan.pdf")[0][0].png)
    assert not pixels.is_unicolor


def test_a_file_that_cannot_be_checked_says_why(tmp_path: Path, make_pdf: Callable[..., Path]) -> None:
    (tmp_path / "notes.txt").write_text("hello")
    (tmp_path / "broken.pdf").write_bytes(b"not a pdf")
    (tmp_path / "empty.pdf").write_bytes(b"")
    locked = make_pdf(name="locked.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="secret")
    for path, message in [
        (tmp_path / "none.pptx", "파일이 없습니다"),
        (tmp_path, "파일이 없습니다"),
        (tmp_path / "notes.txt", "PPTX나 PDF"),
        (tmp_path / "broken.pdf", "손상"),
        (tmp_path / "empty.pdf", "손상"),
        (locked, "암호"),
    ]:
        with pytest.raises(DeckError, match=message):
            deck.slides(path)


def pptx(path: Path, slide_font: str, own_font: str = "") -> Path:
    own = f'<p:embeddedFontLst><p:embeddedFont><p:font typeface="{own_font}"/></p:embeddedFont></p:embeddedFontLst>'
    with zipfile.ZipFile(path, "w") as file:
        file.writestr("[Content_Types].xml", "<Types></Types>")
        file.writestr("ppt/_rels/presentation.xml.rels", "<Relationships></Relationships>")
        file.writestr("ppt/presentation.xml", f'<p><p:notesSz cx="1" cy="1"/>{own if own_font else ""}</p>')
        file.writestr("ppt/slides/slide1.xml", f'<a:latin typeface="{slide_font}"/><a:ea typeface="+mn-ea"/>가나다')
    return path


@pytest.fixture
def few_fonts(monkeypatch: pytest.MonkeyPatch) -> None:
    arial = Path("/System/Library/Fonts/Supplemental/Arial.ttf")
    if not arial.is_file():
        pytest.skip("needs the fonts of macOS")
    monkeypatch.setattr(fonts, "_system_fonts", lambda: {"arial", "menlo"})
    monkeypatch.setattr(fonts, "_office_fonts", lambda: {"malgun gothic": {"regular": arial}})


@pytest.mark.usefixtures("few_fonts")
@pytest.mark.parametrize(
    ("used", "drawn", "replaced"),
    [
        ("Arial", "Arial", []),
        ("Malgun Gothic", "Malgun Gothic", []),
        ("Pretendard", "Malgun Gothic", ["Pretendard"]),
        ("JetBrains Mono", "Menlo", ["JetBrains Mono"]),
    ],
)
def test_a_missing_font_is_replaced_by_one_of_its_kind(
    tmp_path: Path, used: str, drawn: str, replaced: list[str]
) -> None:
    copy = tmp_path / "copy.pptx"
    assert fonts.prepare(pptx(tmp_path / "deck.pptx", used), copy) == replaced
    with zipfile.ZipFile(copy) as file:
        assert f'<a:latin typeface="{drawn}"/>' in file.read("ppt/slides/slide1.xml").decode()
        assert ("Malgun Gothic" in file.read("ppt/presentation.xml").decode()) == (drawn == "Malgun Gothic")


@pytest.mark.usefixtures("few_fonts")
def test_a_font_saved_inside_the_deck_counts_as_missing(tmp_path: Path) -> None:
    source = pptx(tmp_path / "deck.pptx", "Noto Sans KR", own_font="Noto Sans KR")
    assert fonts.prepare(source, tmp_path / "copy.pptx") == ["Noto Sans KR"]
    with zipfile.ZipFile(tmp_path / "copy.pptx") as file:
        assert "Noto Sans KR" not in file.read("ppt/presentation.xml").decode()


def test_an_office_file_that_cannot_be_opened_says_so(tmp_path: Path) -> None:
    (tmp_path / "locked.pptx").write_bytes(b"\xd0\xcf\x11\xe0 what PowerPoint writes when a password is set")
    (tmp_path / "broken.pptx").write_bytes(pptx(tmp_path / "whole.pptx", "Arial").read_bytes()[:200])
    (tmp_path / "text.ppt").write_text("hello")
    with zipfile.ZipFile(tmp_path / "letter.pptx", "w") as file:
        file.writestr("word/document.xml", "<w/>")
    for name in ("locked.pptx", "broken.pptx", "text.ppt", "letter.pptx"):
        with pytest.raises(DeckError, match="암호가 걸려 있거나 손상"):
            deck.slides(tmp_path / name)


@pytest.fixture(scope="module")
def drawn(tmp_path_factory: pytest.TempPathFactory) -> tuple[list[deck.Picture], list[str]]:
    """One deck drawn by LibreOffice: Arial, a font only Office has, and a hidden slide in a font nobody has."""
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    presentation = Presentation()
    for font in ("Arial", "Onyx", "Font Nobody Has"):
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        run = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(8), Inches(2)).text_frame.paragraphs[0].add_run()
        run.text, run.font.size, run.font.name = "Slide title", Pt(60), font
    slide._element.set("show", "0")
    path = tmp_path_factory.mktemp("drawn") / "deck.pptx"
    presentation.save(path)
    return deck.slides(path)


def test_a_pptx_is_drawn_with_every_slide_hidden_ones_too(drawn: tuple[list[deck.Picture], list[str]]) -> None:
    pictures, _ = drawn
    assert [(picture.width, picture.height) for picture in pictures] == [(1600, 1200)] * 3
    assert not any(pymupdf.Pixmap(picture.png).is_unicolor for picture in pictures)


@pytest.mark.skipif("onyx" not in fonts._office_fonts(), reason="needs PowerPoint")
def test_a_font_only_office_has_keeps_its_shape(drawn: tuple[list[deck.Picture], list[str]]) -> None:
    pictures, replaced = drawn
    arial, narrow = _text_width(pictures[0]), _text_width(pictures[1])
    assert narrow < arial * 0.7
    assert replaced == ["Font Nobody Has"]


def _text_width(picture: deck.Picture) -> int:
    grey = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.Pixmap(picture.png))
    dark = [x for x in range(grey.width) if min(grey.samples[x :: grey.stride]) < 128]
    return dark[-1] - dark[0]
