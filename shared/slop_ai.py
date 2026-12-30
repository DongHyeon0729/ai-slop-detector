"""A fresh, tool-free request using the caller's model and reasoning effort."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from slop_session import session_settings

PROVIDERS = {"claude": "Claude Code", "codex": "Codex"}
EFFORTS = ("low", "medium", "high", "xhigh", "max")
CODEX_EFFORTS = ("none", "minimal", *EFFORTS, "ultra")


class AIError(Exception):
    """A message for the person running the check."""


class _Retry(AIError):
    pass


@dataclass(frozen=True)
class Answer:
    data: dict
    dollars: float = 0.0


def add_ai_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--provider", choices=PROVIDERS, help="검사에 쓸 서비스 (기본: 현재 세션, 일반 터미널은 Claude)"
    )
    parser.add_argument("--model", help="이번 검사에 사용할 모델")
    parser.add_argument("--effort", choices=CODEX_EFFORTS, help="이번 검사의 추론 강도")


def _provider() -> str:
    codex = os.getenv("CODEX_THREAD_ID") or os.getenv("CODEX_SESSION_ID")
    claude = os.getenv("CLAUDE_CODE_SESSION_ID") or os.getenv("CLAUDECODE")
    if codex and claude:
        raise AIError("두 세션이 모두 감지됐습니다. --provider claude 또는 --provider codex를 지정하세요.")
    return "codex" if codex else "claude"


@dataclass(frozen=True)
class Client:
    provider: str
    model: str | None = None
    effort: str | None = None

    @classmethod
    def from_args(cls, args: argparse.Namespace) -> Client:
        provider = args.provider or _provider()
        model, effort = (None, None) if args.model and args.effort else session_settings(provider)
        model, effort = args.model or model, args.effort or effort
        if model is not None and (not isinstance(model, str) or not re.fullmatch(r"[\w][\w./:@+\[\]-]*", model)):
            raise AIError("모델 이름을 확인하세요. --model로 지정할 수 있습니다.")
        if effort is not None and effort not in (CODEX_EFFORTS if provider == "codex" else EFFORTS):
            raise AIError("선택한 서비스에서 사용할 수 있는 추론 강도를 --effort로 지정하세요.")
        return cls(provider, model, effort)

    def description(self) -> str:
        return f"{PROVIDERS[self.provider]} 사용 | 모델 {self.model or '기본값'} | 추론 강도 {self.effort or '기본값'}"

    def ask(
        self, system: str, prompt: str, schema: dict, *, images: tuple[bytes, ...] = (), timeout: int = 900
    ) -> Answer:
        # Slide retries are coordinated by the deck so that cancellation stops all workers.
        for delay in (0,) if images else (0, 5, 10):
            if delay:
                time.sleep(delay)
            try:
                with tempfile.TemporaryDirectory(prefix="slop-") as folder:
                    if self.provider == "codex":
                        return self._codex(Path(folder), system, prompt, schema, images, timeout)
                    return self._claude(Path(folder), system, prompt, schema, images, timeout)
            except _Retry:
                if images or delay == 10:
                    raise
        raise AssertionError

    def _run(self, command: list[str], prompt: str, folder: Path, timeout: int) -> subprocess.CompletedProcess:
        env = os.environ.copy()
        for name in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_EFFORT", "CODEX_THREAD_ID", "CODEX_SESSION_ID"):
            env.pop(name, None)
        if self.effort:
            env.pop("CLAUDE_CODE_EFFORT_LEVEL", None)
        name = PROVIDERS[self.provider]
        try:
            return subprocess.run(
                command, input=prompt, text=True, cwd=folder, env=env, timeout=timeout, capture_output=True, check=False
            )
        except FileNotFoundError:
            raise AIError(f"{name}를 찾을 수 없습니다. 설치 여부를 확인하세요.") from None
        except subprocess.TimeoutExpired:
            raise _Retry(f"{name}에서 {timeout // 60}분 안에 응답하지 않았습니다. 잠시 후 다시 실행하세요.") from None

    def _claude(
        self, folder: Path, system: str, prompt: str, schema: dict, images: tuple[bytes, ...], timeout: int
    ) -> Answer:
        command = [
            "claude", "--print", "--safe-mode", "--setting-sources", "user", "--tools", "", "--strict-mcp-config",
            "--disable-slash-commands", "--no-session-persistence", "--system-prompt", system,
            "--json-schema", json.dumps(schema), "--output-format", "stream-json" if images else "json",
        ]  # fmt: skip
        if self.model:
            command += ["--model", self.model]
        if self.effort:
            command += ["--effort", self.effort]
        if images:
            command += ["--input-format", "stream-json", "--verbose"]
            content = [
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(img).decode()},
                }
                for img in images
            ]
            content.append({"type": "text", "text": prompt})
            prompt = json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"
        done = self._run(command, prompt, folder, timeout)
        reply = _claude_result(done.stdout, streaming=bool(images))
        if not done.returncode and not reply.get("is_error") and isinstance(reply.get("structured_output"), dict):
            return Answer(reply["structured_output"], reply.get("total_cost_usd") or 0.0)
        detail = str(reply.get("result") or done.stderr or reply.get("subtype") or "")
        if reply.get("api_error_status") == 401 or re.search(
            r"not logged in|run /login|invalid api key", detail, re.IGNORECASE
        ):
            raise AIError("Claude Code 로그인이 필요합니다. claude auth login으로 로그인하세요.")
        if re.search(r"usage limit|hit your .*limit|limit reached", detail, re.IGNORECASE):
            raise AIError("Claude 사용 한도에 도달했습니다.")
        raise _Retry("Claude의 답을 읽지 못했습니다. 모델과 추론 강도를 확인하세요.")

    def _codex(
        self, folder: Path, system: str, prompt: str, schema: dict, images: tuple[bytes, ...], timeout: int
    ) -> Answer:
        output = folder / "answer.json"
        shape = folder / "schema.json"
        shape.write_text(json.dumps(schema), encoding="utf-8")
        command = [
            "codex", "exec", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check", "--sandbox", "read-only",
            "--disable", "shell_tool", "--disable", "apps", "--disable", "hooks", "--disable", "plugins",
            "-c", "agents.enabled=false", "-c", "features.view_image=false", "-c", 'web_search="disabled"',
            "-c", 'approval_policy="never"', "-c", "project_doc_max_bytes=0",
            "-c", "developer_instructions=" + json.dumps(system, ensure_ascii=False),
            "--output-schema", str(shape), "--output-last-message", str(output),
        ]  # fmt: skip
        if self.model:
            command += ["--model", self.model]
        if self.effort:
            command += ["-c", f'model_reasoning_effort="{self.effort}"']
        for index, png in enumerate(images):
            path = folder / f"image-{index}.png"
            path.write_bytes(png)
            command += ["-i", str(path)]
        done = self._run([*command, "-"], prompt, folder, timeout)
        if done.returncode:
            if re.search(r"not logged in|sign in|codex login|unauthorized", done.stderr, re.IGNORECASE):
                raise AIError("Codex 로그인이 필요합니다. codex login으로 로그인하세요.")
            raise AIError("Codex 검사를 마치지 못했습니다. 설치 버전, 사용 한도, 모델과 추론 강도를 확인하세요.")
        try:
            data = json.loads(output.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise AIError("Codex의 답을 읽지 못했습니다.") from None
        if not isinstance(data, dict) or not all(
            isinstance(data.get(k), list) for k in ("spots", "findings", "marks") if k in schema["properties"]
        ):
            raise AIError("Codex의 검사 결과가 올바르지 않습니다.")
        return Answer(data)


def _claude_result(output: str, *, streaming: bool) -> dict:
    for line in reversed(output.splitlines() if streaming else [output]):
        try:
            result = json.loads(line)
        except ValueError:
            continue
        if isinstance(result, list):
            return next((r for r in reversed(result) if isinstance(r, dict) and r.get("type") == "result"), {})
        if isinstance(result, dict) and (not streaming or result.get("type") == "result"):
            return result
    return {}
