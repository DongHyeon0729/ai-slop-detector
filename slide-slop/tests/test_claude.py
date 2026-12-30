from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from slide_slop import claude
from slide_slop.claude import ClaudeError


def ask() -> claude.Answer:
    return claude.ask("system", [claude.text("This is slide 1, please")], {}, "model", "low")


def test_the_answer_and_its_cost_are_read(fake_claude: Callable[..., None]) -> None:
    fake_claude([{"what": "a"}])
    assert ask() == claude.Answer({"spots": [{"what": "a"}]}, 0.05)


def test_the_reason_of_a_refusal_reaches_the_user(fake_claude: Callable[..., None]) -> None:
    fake_claude(fail_on=(1,))
    with pytest.raises(ClaudeError, match="limit reached"):
        ask()


def test_missing_claude_is_explained(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(ClaudeError, match="Claude Code"):
        ask()


@pytest.mark.parametrize("output", ["", "Segmentation fault", '{"type": "result"}', '{"type": "resu'])
def test_an_unreadable_answer_is_an_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, output: str) -> None:
    script = tmp_path / "claude"
    script.write_text(f"#!/bin/sh\n/bin/cat > /dev/null\n/bin/echo '{output}'\n")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(ClaudeError):
        ask()
