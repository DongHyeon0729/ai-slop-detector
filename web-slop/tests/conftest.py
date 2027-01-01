from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from web_slop import check, cli
from web_slop.capture import Capture, Element, PageView, Piece
from web_slop.model import Box, Screen

SPOT = {
    "what": "아이콘을 얹은 카드 3개",
    "why": "서로 다른 내용을 같은 상자에 나눠 담았습니다.",
    "rules": ["same-cards", "filler-icon"],
    "elements": [2],
    "area": [],
    "strength": 7,
}
WHOLE = {**SPOT, "what": "보라색 강조색", "why": "색에 뜻이 없습니다.", "rules": ["stock-palette"], "elements": []}


def install_command(path: Path, python: str) -> None:
    """A stand-in on the PATH. The shell starts Python, because a #! line cannot hold a path with spaces."""
    path.with_suffix(".py").write_text(python)
    path.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{path}.py" "$@"\n')
    path.chmod(0o755)


def _element(number: int, box: tuple[int, int, int, int], kind: str) -> Element:
    return Element(
        number, Box(*box), f"#e{number}", f'#{number} {kind} | {box[0]},{box[1]} | "text {number}"', f"same {number}"
    )


@pytest.fixture
def page() -> Capture:
    """Two slices of 1,000 px. Element 2 lies across the cut, 4 is on the phone."""
    wide = PageView(
        Screen.WIDE,
        1440,
        2000,
        500,
        (Piece(0, 1000, b"png", b"webp 1"), Piece(1000, 1000, b"png", b"webp 2")),
        (
            _element(1, (0, 0, 1440, 700), "section"),
            _element(2, (100, 900, 1300, 1200), "group of 3 cards"),
            _element(3, (100, 1500, 300, 1540), "link"),
        ),
        {"dead-control": (3,)},
        {"sections": [{"id": 1}]},
    )
    phone = PageView(
        Screen.PHONE, 390, 900, 0, (Piece(0, 900, b"png", b"webp 3"),), (_element(4, (0, 100, 390, 400), "text"),)
    )
    return Capture("https://example.com/", "Example", wide, phone, b"overview", b"sheet")


@pytest.fixture
def ai_bin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, page: Capture) -> Path:
    for key in list(os.environ):
        if key.startswith(("CODEX", "CLAUDE", "ANTHROPIC", "AI_AGENT")):
            monkeypatch.delenv(key)
    folder = tmp_path / "bin"
    folder.mkdir()
    monkeypatch.setenv("PATH", str(folder))
    monkeypatch.setattr(check, "WAITS", (0, 0))
    monkeypatch.setattr(check, "capture", lambda *_: page)
    monkeypatch.setattr(cli, "STATE", tmp_path / "state")
    monkeypatch.setattr(cli, "REPORTS", tmp_path / "reports")
    return folder


@pytest.fixture
def fake_claude(ai_bin: Path) -> Callable[..., None]:
    """Answers every question about a slice with `slices` and the one about the page with `whole`."""

    def install(
        slices: list[dict[str, object]] | None = None,
        whole: list[dict[str, object]] | None = None,
        fail_on: tuple[str, ...] = (),
    ) -> None:
        def answer(spots: list[dict[str, object]] | None) -> str:
            return json.dumps({"type": "result", "structured_output": {"spots": spots or []}, "total_cost_usd": 0.05})

        failure = json.dumps({"type": "result", "is_error": True, "result": "limit reached"})
        install_command(
            ai_bin / "claude",
            "import sys\n"
            "question = sys.stdin.read()\n"
            f"if any(text in question for text in {fail_on!r}): print({failure!r})\n"
            f"elif 'is slice ' in question: print({answer(slices)!r})\n"
            f"else: print({answer(whole)!r})\n",
        )

    return install
