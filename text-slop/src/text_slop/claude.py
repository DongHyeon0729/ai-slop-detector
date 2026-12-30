"""One question to Claude through the Claude Code CLI, on the user's own subscription: no tools, no saved session."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass

_SESSION = re.compile(r"^(CLAUDECODE|CLAUDE_CODE_|CLAUDE_AGENT|CLAUDE_EFFORT|CLAUDE_PID|AI_AGENT)")


class ClaudeError(Exception):
    """str() is a Korean sentence for the user."""


@dataclass(frozen=True)
class Claude:
    effort: str = "medium"
    time_limit: int = 900

    def ask(self, model: str, system: str, prompt: str, schema: dict) -> dict:
        for attempt in (1, 2, 3):
            try:
                return self._once(model, system, prompt, schema)
            except _Retry as error:
                if attempt == 3:
                    raise ClaudeError(str(error)) from error
                time.sleep(5 * attempt)
        raise AssertionError

    def _once(self, model: str, system: str, prompt: str, schema: dict) -> dict:
        command = [
            "claude", "-p", "--safe-mode", "--model", model, "--effort", self.effort, "--tools", "",
            "--strict-mcp-config", "--no-session-persistence", "--output-format", "json",
            "--system-prompt", system, "--json-schema", json.dumps(schema),
        ]  # fmt: skip
        env = {k: v for k, v in os.environ.items() if not _SESSION.match(k)}
        try:
            # Claude starts in an empty folder, so that no project instructions reach it.
            with tempfile.TemporaryDirectory(prefix="text-slop-") as folder:
                done = subprocess.run(
                    command,
                    input=prompt,
                    capture_output=True,
                    text=True,
                    timeout=self.time_limit,
                    env=env,
                    cwd=folder,
                    check=False,
                )
        except FileNotFoundError:
            raise ClaudeError("Claude Code를 찾을 수 없습니다. 설치하거나 --quick으로 실행하세요.") from None
        except subprocess.TimeoutExpired:
            raise _Retry(
                f"Claude가 {self.time_limit // 60}분 안에 응답하지 않았습니다. 잠시 후 다시 실행하세요."
            ) from None
        try:
            reply = json.loads(done.stdout)
        except json.JSONDecodeError:
            reply = {}
        if isinstance(reply, list):
            reply = next((m for m in reversed(reply) if m.get("type") == "result"), {})
        if (
            reply.get("subtype") == "success"
            and not reply.get("is_error")
            and isinstance(reply.get("structured_output"), dict)
        ):
            return reply["structured_output"]
        detail = str(reply.get("result") or done.stderr or reply.get("subtype") or f"exit {done.returncode}")
        status = reply.get("api_error_status")
        if status == 401 or re.search(r"not logged in|run /login|invalid api key", detail, re.IGNORECASE):
            raise ClaudeError("Claude Code 로그인이 필요합니다. 터미널에서 claude를 실행해 로그인하세요.")
        if re.search(r"usage limit|hit your .*limit", detail, re.IGNORECASE):
            raise ClaudeError(
                "Claude 사용 한도에 도달했습니다. 한도가 초기화된 뒤 다시 실행하거나 --quick으로 실행하세요."
            )
        raise _Retry(
            f"Claude가 요청을 처리하지 못했습니다. ({detail.strip().splitlines()[0][:160] if detail.strip() else '응답 없음'})"
        )


class _Retry(Exception):
    pass
