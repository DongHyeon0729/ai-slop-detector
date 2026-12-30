"""Resolve only the session that started the command. Never use another session as a fallback."""

from __future__ import annotations

import json
import os
import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path


def _one_file(paths: Iterator[Path]) -> Path | None:
    first = next(paths, None)
    return first if next(paths, None) is None else None


def _rollout(home: Path, thread: str) -> Path | None:
    sessions = home / "sessions"
    database = _one_file(home.glob("state_[0-9]*.sqlite"))
    if database:
        try:
            with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.2)) as db:
                row = db.execute("SELECT rollout_path FROM threads WHERE id = ?", (thread,)).fetchone()
            if row and row[0]:
                path = Path(row[0]).resolve()
                if path.is_relative_to(sessions.resolve()) and path.suffix == ".jsonl":
                    return path
                return None
        except sqlite3.Error:
            pass
    path = _one_file(sessions.glob(f"*/*/*/rollout-*-{thread}*.jsonl*"))
    if path and path.name.endswith(f"-{thread}.jsonl") and path.resolve().is_relative_to(sessions.resolve()):
        return path
    return None


def _codex_settings(thread: str) -> tuple[str | None, str | None]:
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    path = _rollout(home, thread)
    if not path:
        return None, None
    active = None
    settings = None, None
    with path.open("rb") as stream:
        meta = json.loads(next(stream, b"{}"))
        if meta.get("type") != "session_meta" or meta["payload"].get("id") != thread:
            return None, None
        for line in stream:
            if b'"turn_context"' in line[:150]:
                row = json.loads(line)
                if row.get("type") == "turn_context":
                    data = row["payload"]
                    if active is None or data.get("turn_id") == active:
                        settings = data.get("model"), data.get("effort")
            elif any(key in line[:200] for key in (b'"task_started"', b'"task_complete"', b'"turn_aborted"')):
                row = json.loads(line)
                if row.get("type") != "event_msg":
                    continue
                event = row["payload"]
                if event.get("type") == "task_started":
                    active = event.get("turn_id")
                    settings = None, None
                elif event.get("type") in ("task_complete", "turn_aborted") and event.get("turn_id") == active:
                    settings = None, None
    return settings


def _claude_model(session: str) -> str | None:
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    path = _one_file((home / "projects").glob(f"*/{session}.jsonl"))
    if not path or not path.resolve().is_relative_to((home / "projects").resolve()):
        return None
    model = None
    with path.open("rb") as stream:
        for line in stream:
            if b'"assistant"' not in line or b'"model"' not in line:
                continue
            row = json.loads(line)
            if row.get("sessionId") != session or row.get("type") != "assistant" or row.get("isSidechain"):
                continue
            current = row.get("message", {}).get("model")
            if current and current != "<synthetic>":
                model = current
    return model


def session_settings(provider: str) -> tuple[str | None, str | None]:
    """Consult explicit session metadata, leaving unresolved fields to the provider CLI."""
    if provider == "codex":
        session = os.getenv("CODEX_THREAD_ID") or os.getenv("CODEX_SESSION_ID")
        model, effort = os.getenv("CODEX_MODEL"), os.getenv("CODEX_REASONING_EFFORT")
    else:
        session = os.getenv("CLAUDE_CODE_SESSION_ID")
        model, effort = os.getenv("CLAUDE_MODEL"), os.getenv("CLAUDE_EFFORT")
    if session and re.fullmatch(r"[a-zA-Z0-9_-]+", session):
        try:
            if provider == "codex":
                current_model, current_effort = _codex_settings(session)
                model, effort = current_model or model, current_effort or effort
            else:
                model = _claude_model(session) or model
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
    return model, effort
