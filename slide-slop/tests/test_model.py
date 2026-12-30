from __future__ import annotations

import json
from pathlib import Path

import pytest

from slide_slop.model import Box, Level, Report, Slide, Spot


def test_a_box_from_pixels_is_kept_inside_the_slide() -> None:
    assert Box.from_pixels([-40, 100, 1700, 450], 1600, 900) == Box(0.0, 0.1111, 1.0, 0.5)


def test_a_box_with_swapped_corners_is_turned_the_right_way() -> None:
    assert Box.from_pixels([800, 450, 400, 90], 1600, 900) == Box(0.25, 0.1, 0.5, 0.5)


@pytest.mark.parametrize("corners", [[1700, 0, 1800, 90], [10, 10, 10, 90], [1, 2, 3], []])
def test_a_box_that_shows_nothing_is_dropped(corners: list[float]) -> None:
    assert Box.from_pixels(corners, 1600, 900) is None


def test_a_saved_report_loads_unchanged(tmp_path: Path) -> None:
    spot = Spot(1, Level.WEAK, ("banner", "symbol"), "파란 띠", "요약을 색 띠에 담았다.", (Box(0.1, 0.2, 0.9, 0.3),))
    slides = (Slide(1, "slides/001.png", True), Slide(2, "slides/002.png", False))
    report = Report("발표.pptx", "2026-12-30 18:00", slides, (spot,), ("Aptos",))
    report.save(tmp_path / "report.json")
    assert Report.load(tmp_path / "report.json") == report


def test_a_report_of_another_format_is_refused(tmp_path: Path) -> None:
    (tmp_path / "report.json").write_text(json.dumps({"format": 99}))
    with pytest.raises(ValueError, match="format"):
        Report.load(tmp_path / "report.json")
