from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from slop_ai import AIError, Answer, Client


def ask() -> Answer:
    return Client("claude").ask("system", "This is slide 1, please", {"properties": {"spots": {}}}, images=(b"png",))


def test_the_answer_and_its_cost_are_read(fake_claude: Callable[..., None]) -> None:
    fake_claude([{"what": "a"}])
    assert ask() == Answer({"spots": [{"what": "a"}]}, 0.05)


def test_the_reason_of_a_refusal_reaches_the_user(fake_claude: Callable[..., None]) -> None:
    fake_claude(fail_on=(1,))
    with pytest.raises(AIError, match="사용 한도"):
        ask()


def test_missing_claude_is_explained(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(AIError, match="Claude Code"):
        ask()


@pytest.mark.parametrize("output", ["", "Segmentation fault", '{"type": "result"}', '{"type": "resu'])
def test_an_unreadable_answer_is_an_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, output: str) -> None:
    script = tmp_path / "claude"
    script.write_text(f"#!/bin/sh\n/bin/cat > /dev/null\n/bin/echo '{output}'\n")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(AIError):
        ask()
