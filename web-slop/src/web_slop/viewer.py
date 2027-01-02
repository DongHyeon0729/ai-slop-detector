"""Draw a report on its web page as one file that needs nothing else."""

from __future__ import annotations

import base64
import json
import re
from dataclasses import asdict
from importlib import resources
from pathlib import Path

from web_slop.model import Report, Screen
from web_slop.report import LEVEL_NAMES, SCREEN_NAMES
from web_slop.rules import BY_ID

DATA_MARK = "/*REPORT*/null"


def page(report: Report, folder: Path) -> str:
    views = [
        {
            **asdict(view),
            "tiles": [{**asdict(tile), "image": _inline(folder, view.screen, tile.image)} for tile in view.tiles],
        }
        for view in report.views
    ]
    data = {
        "title": report.title or report.address,
        "address": report.address,
        "views": views,
        "spots": [asdict(spot) for spot in report.spots],
        "page_checked": report.page_checked,
        "rules": {rule.id: rule.name for rule in BY_ID.values()},
        "levels": LEVEL_NAMES,
        "screens": SCREEN_NAMES,
    }
    # A web page can put any text into a finding, so no "<" may reach the file as markup.
    safe = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    template = resources.files("web_slop").joinpath("viewer.html").read_text(encoding="utf-8")
    return template.replace(DATA_MARK, safe)


def _inline(folder: Path, screen: Screen, path: str) -> str:
    image = folder / path
    if (
        not re.fullmatch(rf"tiles/{screen}-[0-9]{{2}}\.webp", path)
        or image.parent.is_symlink()
        or image.is_symlink()
        or not image.is_file()
    ):
        raise ValueError(f"invalid tile picture: {path!r}")
    return f"data:image/webp;base64,{base64.b64encode(image.read_bytes()).decode()}"
