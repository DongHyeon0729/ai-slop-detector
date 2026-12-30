from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from pathlib import Path

import pymupdf
import pytest

from slide_slop import check, cli

SPOT = {
    "what": "같은 크기 상자 3개",
    "why": "짧은 글을 똑같은 상자에 나눠 담았다.",
    "rules": ["same-boxes", "hollow-box"],
    "boxes": [[160, 90, 800, 450]],
    "strength": 7,
}


@pytest.fixture
def make_pdf(tmp_path: Path) -> Callable[..., Path]:
    def make(pages: int = 1, size: tuple[int, int] = (1280, 720), name: str = "deck.pdf", **save: object) -> Path:
        with pymupdf.open() as document:
            for number in range(1, pages + 1):
                document.new_page(width=size[0], height=size[1]).insert_text((90, 90), f"Slide {number}", fontsize=40)
            document.save(tmp_path / name, **save)
        return tmp_path / name

    return make


@pytest.fixture
def ai_bin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for key in list(os.environ):
        if key.startswith(("CODEX", "CLAUDE", "ANTHROPIC", "AI_AGENT")):
            monkeypatch.delenv(key)
    folder = tmp_path / "bin"
    folder.mkdir()
    monkeypatch.setenv("PATH", str(folder))
    monkeypatch.setattr(check, "WAITS", (0, 0))
    monkeypatch.setattr(cli, "LAST", tmp_path / "state/last")

    return folder


@pytest.fixture
def fake_claude(ai_bin: Path) -> Callable[..., None]:
    def install(spots: list[dict[str, object]] | None = None, fail_on: tuple[int, ...] = ()) -> None:
        answer = {"type": "result", "structured_output": {"spots": spots or []}, "total_cost_usd": 0.05}
        failure = {"type": "result", "is_error": True, "result": "limit reached"}
        script = ai_bin / "claude"
        script.write_text(
            f"#!{sys.executable}\n"
            "import sys\n"
            "question = sys.stdin.read()\n"
            f"failed = any(f'is slide {{n}},' in question for n in {fail_on!r})\n"
            f"print({json.dumps(failure)!r} if failed else {json.dumps(answer)!r})\n"
        )
        script.chmod(0o755)

    return install
