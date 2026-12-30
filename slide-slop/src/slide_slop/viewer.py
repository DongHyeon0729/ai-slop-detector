"""Draw a report on its slides as one web page that needs nothing else."""

from __future__ import annotations

import base64
import json
from dataclasses import asdict
from importlib import resources
from pathlib import Path

import pymupdf

from slide_slop.model import Report
from slide_slop.report import FONT_NOTICE, LEVEL_NAMES
from slide_slop.rules import BY_ID

DATA_MARK = "/*REPORT*/null"
BIG_PNG = 300_000  # bytes


def page(report: Report, folder: Path) -> str:
    slides = []
    for slide in report.slides:
        expected = f"slides/{slide.number:03d}.png"
        image = folder / expected
        if slide.image != expected or image.parent.is_symlink() or image.is_symlink() or not image.is_file():
            raise ValueError("Invalid slide image")
        slides.append({**asdict(slide), "image": _inline(image)})
    data = {
        "deck": report.deck,
        "slides": slides,
        "spots": [asdict(spot) for spot in report.spots],
        "rules": {rule.id: rule.name for rule in BY_ID.values()},
        "levels": LEVEL_NAMES,
        "font_notice": f"{FONT_NOTICE} {', '.join(report.replaced_fonts)}" if report.replaced_fonts else "",
    }
    # A deck can put any text into a finding, so no "<" may reach the page as markup.
    safe = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    template = resources.files("slide_slop").joinpath("viewer.html").read_text()
    return template.replace(DATA_MARK, safe)


def _inline(image: Path) -> str:
    """The picture as a data URL. A big PNG is mostly photographs, which JPEG keeps smaller."""
    data, kind = image.read_bytes(), "png"
    if len(data) > BIG_PNG:
        data, kind = pymupdf.Pixmap(data).tobytes("jpeg", jpg_quality=88), "jpeg"
    return f"data:image/{kind};base64,{base64.b64encode(data).decode()}"
