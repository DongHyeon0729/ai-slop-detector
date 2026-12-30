import argparse
import json
import os
import sqlite3
import subprocess

import pytest
from slop_ai import AIError, Client, add_ai_options


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    for name in list(os.environ):
        if name.startswith(("CLAUDE", "CODEX", "ANTHROPIC")):
            monkeypatch.delenv(name)
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))


def client(*args):
    parser = argparse.ArgumentParser()
    add_ai_options(parser)
    return Client.from_args(parser.parse_args(args))


def records(path, *rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))


def test_terminal_delegates_to_claude_defaults(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_MODEL", "terminal-model")
    monkeypatch.setenv("CLAUDE_CODE_EFFORT_LEVEL", "low")
    assert client() == Client("claude")

    def run(command, **kwargs):
        assert command[0] == "claude"
        assert "--model" not in command and "--effort" not in command
        assert kwargs["env"]["ANTHROPIC_MODEL"] == "terminal-model"
        assert kwargs["env"]["CLAUDE_CODE_EFFORT_LEVEL"] == "low"
        assert command[command.index("--setting-sources") + 1] == "user"
        assert "--safe-mode" in command and "--no-session-persistence" in command
        assert command[command.index("--tools") + 1] == ""
        return subprocess.CompletedProcess(command, 0, '{"type":"result","structured_output":{"marks":[]}}', "")

    monkeypatch.setattr(subprocess, "run", run)
    assert client().ask("system", "check", {"properties": {"marks": {}}}).data == {"marks": []}


def test_current_claude_model_and_effort_and_explicit_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "my-chat")
    monkeypatch.setenv("CLAUDE_EFFORT", "high")
    monkeypatch.setenv("CLAUDE_CODE_EFFORT_LEVEL", "low")
    folder = tmp_path / "claude/projects/project"
    assistant = {"type": "assistant", "sessionId": "my-chat", "message": {"model": "active[1m]", "content": "private"}}
    records(
        folder / "my-chat.jsonl",
        {**assistant, "message": {"model": "previous"}},
        assistant,
        {**assistant, "message": {"model": "other"}, "isSidechain": True},
        {**assistant, "message": {"model": "<synthetic>"}},
    )
    records(folder / "unrelated.jsonl", {**assistant, "message": {"model": "unrelated"}})
    assert client() == Client("claude", "active[1m]", "high")
    assert client("--model", "manual") == Client("claude", "manual", "high")
    assert client("--provider", "codex") == Client("codex")

    def run(command, **kwargs):
        assert command[command.index("--model") + 1] == "active[1m]"
        assert command[command.index("--effort") + 1] == "medium"
        assert "CLAUDE_CODE_EFFORT_LEVEL" not in kwargs["env"]
        assert command[command.index("--output-format") + 1] == "stream-json"
        assert "private" not in kwargs["input"] and "private" not in str(command)
        return subprocess.CompletedProcess(
            command, 0, '{"type":"init"}\n{"type":"result","structured_output":{"spots":[]}}\n', ""
        )

    monkeypatch.setattr(subprocess, "run", run)
    assert client("--effort", "medium").ask("system", "inspect", {}, images=(b"example",)).data == {"spots": []}


@pytest.mark.parametrize("indexed", [True, False])
def test_codex_uses_the_exact_thread_and_last_turn(monkeypatch, tmp_path, indexed):
    monkeypatch.setenv("CODEX_THREAD_ID", "current")
    home = tmp_path / "codex"
    folder = home / "sessions/2026/01/01"
    path = folder / ("rollout-time-current_replacement.jsonl" if indexed else "rollout-time-current.jsonl")
    meta = {"type": "session_meta", "payload": {"id": "current"}}
    context = {"type": "turn_context", "payload": {"model": "current-model", "effort": "xhigh", "turn_id": "new"}}
    records(
        path,
        meta,
        {"type": "turn_context", "payload": {"model": "previous", "effort": "minimal"}},
        {"type": "event_msg", "payload": {"type": "task_started", "turn_id": "new"}},
        context,
        {"type": "response_item", "payload": {"text": "private", "model": "other"}},
    )
    records(folder / "rollout-time-other.jsonl", meta, {"type": "turn_context", "payload": {"model": "wrong"}})
    if indexed:
        with sqlite3.connect(home / "state_5.sqlite") as db:
            db.execute("CREATE TABLE threads(id TEXT, rollout_path TEXT)")
            db.execute("INSERT INTO threads VALUES (?,?)", ("current", str(path)))
    assert client() == Client("codex", "current-model", "xhigh")
    assert client("--effort", "max") == Client("codex", "current-model", "max")
    assert client("--provider", "claude") == Client("claude")
    records(path, meta, context, {"type": "event_msg", "payload": {"type": "task_started", "turn_id": "newer"}})
    assert client() == Client("codex")


def test_unavailable_settings_do_not_switch_providers(monkeypatch, tmp_path):
    monkeypatch.setenv("CODEX_THREAD_ID", "current")
    assert client() == Client("codex")
    path = tmp_path / "codex/sessions/2026/01/01/rollout-time-current.jsonl"
    records(
        path,
        {"type": "session_meta", "payload": {"id": "other"}},
        {"type": "turn_context", "payload": {"model": "other"}},
    )
    assert client() == Client("codex")
    path.write_text("bad data")
    assert client() == Client("codex")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "nested")
    with pytest.raises(AIError, match="--provider"):
        client()
    assert client("--provider", "claude") == Client("claude")


def test_no_service_fallback_and_no_prompt_in_error(monkeypatch):
    calls = []

    def fail(command, **kwargs):
        calls.append(command[0])
        assert "--ephemeral" in command and "--ignore-user-config" in command
        assert "read-only" in command and "shell_tool" in command and "apps" in command
        assert "resume" not in command
        return subprocess.CompletedProcess(command, 1, "", "error: private text")

    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(AIError, match="Codex") as err:
        client("--provider", "codex").ask("system", "private text", {})
    assert "private" not in str(err.value)
    assert calls == ["codex"]


@pytest.mark.parametrize("scenario", ["ambiguous", "finished", "inherited"])
def test_only_a_live_unambiguous_codex_turn_takes_precedence(scenario, monkeypatch, tmp_path):
    monkeypatch.setenv("CODEX_THREAD_ID", "mine")
    path = tmp_path / "codex/sessions/2026/01/01/rollout-time-mine.jsonl"
    meta = {"type": "session_meta", "payload": {"id": "mine"}}
    start = {"type": "event_msg", "payload": {"type": "task_started", "turn_id": "one"}}
    context = {"type": "turn_context", "payload": {"model": "active", "effort": "low", "turn_id": "one"}}
    records(path, meta, start, context)
    if scenario == "inherited":
        monkeypatch.setenv("CODEX_MODEL", "old")
        monkeypatch.setenv("CODEX_REASONING_EFFORT", "high")
        assert client() == Client("codex", "active", "low")
    else:
        if scenario == "ambiguous":
            records(path.with_name("rollout-time-mine_replacement.jsonl"), meta, start)
        else:
            end = {"type": "event_msg", "payload": {"type": "task_complete", "turn_id": "one"}}
            records(path, meta, start, context, end)
        assert client() == Client("codex")
