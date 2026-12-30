from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

import pytest
from slop_ai import AIError, Client

from slide_slop.check import check
from slide_slop.model import Level
from tests.conftest import SPOT


def quiet(done: int, total: int) -> None:
    pass


def test_strength_decides_the_level_and_the_worst_spot_comes_first(
    make_pdf: Callable[..., Path], fake_claude: Callable[..., None], tmp_path: Path
) -> None:
    fake_claude([{**SPOT, "strength": strength} for strength in (3, 4, 9, 6)])
    report = check(make_pdf(), tmp_path / "out", quiet, Client("claude"))
    assert [spot.level for spot in report.spots] == [Level.CLEAR, Level.CLEAR, Level.WEAK, Level.MINOR]
    assert len(report.slop) == 3


def test_spots_keep_their_slide_and_place(
    make_pdf: Callable[..., Path], fake_claude: Callable[..., None], tmp_path: Path
) -> None:
    fake_claude([SPOT])
    report = check(make_pdf(pages=3), tmp_path / "out", quiet, Client("claude"))
    assert [spot.slide for spot in report.spots] == [1, 2, 3]
    box = report.spots[0].boxes[0]
    assert (box.left, box.top, box.right, box.bottom) == (0.1, 0.1, 0.5, 0.5)
    assert all((tmp_path / "out" / slide.image).is_file() for slide in report.slides)


def test_a_spot_without_a_usable_box_or_rule_is_dropped(
    make_pdf: Callable[..., Path], fake_claude: Callable[..., None], tmp_path: Path
) -> None:
    fake_claude([{**SPOT, "boxes": [[5000, 5000, 6000, 6000]]}, {**SPOT, "rules": []}])
    assert check(make_pdf(), tmp_path / "out", quiet, Client("claude")).spots == ()


def test_one_failed_slide_is_marked_and_the_others_are_kept(
    make_pdf: Callable[..., Path], fake_claude: Callable[..., None], tmp_path: Path
) -> None:
    fake_claude([SPOT], fail_on=(2,))
    report = check(make_pdf(pages=3), tmp_path / "out", quiet, Client("claude"))
    assert [slide.checked for slide in report.slides] == [True, False, True]
    assert [spot.slide for spot in report.spots] == [1, 3]


def test_when_every_slide_fails_nothing_is_written(
    make_pdf: Callable[..., Path], fake_claude: Callable[..., None], tmp_path: Path
) -> None:
    fake_claude(fail_on=(1, 2))
    with pytest.raises(AIError, match="사용 한도"):
        check(make_pdf(pages=2), tmp_path / "out", quiet, Client("claude"))
    assert not (tmp_path / "out").exists()


def test_ctrl_c_ends_the_check_at_once(
    make_pdf: Callable[..., Path], fake_claude: Callable[..., None], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def interrupt(done: int, total: int) -> None:
        raise KeyboardInterrupt

    fake_claude(fail_on=(2,))
    monkeypatch.setattr("slide_slop.check.WAITS", (30, 30))
    started = time.monotonic()
    with pytest.raises(KeyboardInterrupt):
        check(make_pdf(pages=2), tmp_path / "out", interrupt, Client("claude"))
    assert time.monotonic() - started < 10
