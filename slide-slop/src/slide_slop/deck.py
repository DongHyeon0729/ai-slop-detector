"""Turn a deck file into slide images. A PDF is the one form everything passes through."""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from slide_slop import fonts

pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)

POWERPOINT = {".pptx", ".potx", ".ppsx"}
OFFICE = {*POWERPOINT, ".ppt", ".odp"}
OLD_OFFICE_FILE = b"\xd0\xcf\x11\xe0"
SOFFICE = ("soffice", "/Applications/LibreOffice.app/Contents/MacOS/soffice")
CONVERT_SECONDS = 180
SLIDE_PIXELS = 1600
SHEET_PIXELS = 1900
THUMBNAIL_PIXELS = 300


class DeckError(Exception):
    """The file cannot be read. The message is Korean and shown to the user."""


@dataclass(frozen=True)
class Picture:
    """A rendered image with its size, ready to be sent or saved."""

    png: bytes
    width: int
    height: int


def slides(deck: Path) -> tuple[list[Picture], list[str]]:
    """Render every slide. The second value names fonts this Mac lacks, which were replaced."""
    if not deck.is_file():
        raise DeckError(f"파일이 없습니다: {deck}")
    kind = deck.suffix.lower()
    if kind == ".pdf":
        return _render(deck), []
    if kind not in OFFICE:
        raise DeckError(f"PPTX나 PDF 파일만 검사할 수 있습니다: {deck.name}")
    with tempfile.TemporaryDirectory(prefix="slide-slop-") as folder:
        pdf, replaced = _office_to_pdf(deck, Path(folder))
        return _render(pdf), replaced


def overview(pictures: list[Picture]) -> Picture:
    """All slides on one numbered sheet, large enough to see what the slides share."""
    label, gap, count = 16, 8, len(pictures)
    shape = max(p.height / p.width for p in pictures)

    def slide_width(columns: int) -> float:
        rows = math.ceil(count / columns)
        return min(THUMBNAIL_PIXELS, SHEET_PIXELS / columns - gap, (SHEET_PIXELS / rows - label - gap) / shape)

    columns = max(range(1, count + 1), key=slide_width)
    width = slide_width(columns)
    height, rows = width * shape, math.ceil(count / columns)
    with pymupdf.open() as document:
        page = document.new_page(width=columns * (width + gap), height=rows * (height + label + gap))
        page.draw_rect(page.rect, color=None, fill=(0.35, 0.35, 0.35))
        for index, picture in enumerate(pictures):
            left = (index % columns) * (width + gap) + gap / 2
            top = (index // columns) * (height + label + gap)
            page.insert_text((left, top + label - 3), str(index + 1), fontsize=14, color=(1, 1, 1))
            page.insert_image(pymupdf.Rect(left, top + label, left + width, top + label + height), stream=picture.png)
        return _picture(page, 1)


def _render(pdf: Path) -> list[Picture]:
    try:
        document = pymupdf.open(pdf)
    except (pymupdf.FileDataError, pymupdf.EmptyFileError) as error:
        raise DeckError(f"파일이 손상되어 읽을 수 없습니다: {pdf.name}") from error
    with document:
        if document.needs_pass:
            raise DeckError(f"암호가 걸려 있어 읽을 수 없습니다: {pdf.name}")
        if document.page_count == 0:
            raise DeckError(f"슬라이드가 없습니다: {pdf.name}")
        return [_picture(page, SLIDE_PIXELS / max(page.rect.width, page.rect.height)) for page in document]


def _picture(page: pymupdf.Page, scale: float) -> Picture:
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
    return Picture(pixmap.tobytes("png"), pixmap.width, pixmap.height)


def _office_to_pdf(deck: Path, folder: Path) -> tuple[Path, list[str]]:
    source, replaced = folder / f"deck{deck.suffix.lower()}", []
    unreadable = DeckError(f"암호가 걸려 있거나 손상되어 읽을 수 없습니다: {deck.name}")
    if deck.suffix.lower() in POWERPOINT:
        try:
            replaced = fonts.prepare(deck, source)
        except (zipfile.BadZipFile, KeyError) as error:
            raise unreadable from error
    elif zipfile.is_zipfile(deck) or _starts_with(deck, OLD_OFFICE_FILE):
        shutil.copyfile(deck, source)
    else:
        raise unreadable
    pdf_filter = 'pdf:impress_pdf_Export:{"ExportHiddenSlides":{"type":"boolean","value":"true"}}'
    command = ["--headless", f"-env:UserInstallation={(folder / 'profile').as_uri()}", "--convert-to", pdf_filter]
    for program in SOFFICE:
        try:
            subprocess.run(
                [program, *command, "--outdir", str(folder), str(source)],
                capture_output=True,
                timeout=CONVERT_SECONDS,
                check=False,
            )
            break
        except FileNotFoundError:
            continue
        except subprocess.TimeoutExpired as error:
            raise DeckError(
                f"{CONVERT_SECONDS}초 안에 변환하지 못했습니다. PDF로 저장한 뒤 다시 검사하세요."
            ) from error
    else:
        raise DeckError("PPTX를 읽으려면 LibreOffice가 필요합니다. PDF로 저장한 뒤 다시 검사하세요.")
    pdf = folder / "deck.pdf"
    if not pdf.is_file():
        raise unreadable
    return pdf, replaced


def _starts_with(path: Path, mark: bytes) -> bool:
    with path.open("rb") as file:
        return file.read(len(mark)) == mark
