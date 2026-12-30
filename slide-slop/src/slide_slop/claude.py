"""One question to Claude through the installed Claude Code command, answered as JSON."""

from __future__ import annotations

import base64
import json
import subprocess
from dataclasses import dataclass
from typing import Any


class ClaudeError(Exception):
    """No usable answer. The message is Korean and shown to the user."""


@dataclass(frozen=True)
class Answer:
    data: dict[str, Any]
    dollars: float


def image(png: bytes) -> dict[str, Any]:
    source = {"type": "base64", "media_type": "image/png", "data": base64.b64encode(png).decode()}
    return {"type": "image", "source": source}


def text(words: str) -> dict[str, Any]:
    return {"type": "text", "text": words}


def ask(system: str, content: list[dict[str, Any]], schema: dict[str, Any], model: str, effort: str) -> Answer:
    command = [
        "claude", "--print", "--model", model, "--effort", effort, "--system-prompt", system,
        "--json-schema", json.dumps(schema), "--tools", "", "--setting-sources", "", "--strict-mcp-config",
        "--disable-slash-commands", "--no-session-persistence",
        "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
    ]  # fmt: skip
    message = json.dumps({"type": "user", "message": {"role": "user", "content": content}})
    try:
        done = subprocess.run(command, input=message + "\n", capture_output=True, text=True, timeout=300, check=False)
    except FileNotFoundError as error:
        raise ClaudeError("Claude Code가 설치되어 있어야 합니다.") from error
    except subprocess.TimeoutExpired as error:
        raise ClaudeError("Claude가 5분 안에 답하지 않았습니다.") from error
    result = _result(done.stdout)
    if result.get("is_error") or not isinstance(result.get("structured_output"), dict):
        raise ClaudeError(str(result.get("result") or done.stderr.strip() or "Claude의 답을 읽지 못했습니다.")[:300])
    return Answer(result["structured_output"], result.get("total_cost_usd") or 0.0)


def _result(output: str) -> dict[str, Any]:
    """The last event of a finished run. Empty when the output was cut off."""
    for line in reversed(output.splitlines()):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "result":
            return event
    return {}
