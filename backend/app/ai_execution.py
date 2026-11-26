"""Codex CLI execution with structured results and durable event callbacks.

The CLI uses the user's existing supported authentication. No API key fallback exists.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import threading
import uuid
from pathlib import Path
from typing import Any, Callable

from app.process_manager import ProcessResult, run_process

PLAN_SCHEMA = {"type": "object", "properties": {
    "summary": {"type": "string"},
    "tasks": {"type": "array", "items": {"type": "string"}},
    "acceptance_criteria": {"type": "array", "items": {"type": "string"}},
    "validation_commands": {"type": "array", "items": {"type": "string"}},
}, "required": ["summary", "tasks", "acceptance_criteria", "validation_commands"], "additionalProperties": False}
REVIEW_SCHEMA = {"type": "object", "properties": {
    "verdict": {"type": "string", "enum": ["pass", "fail"]},
    "findings": {"type": "array", "items": {"type": "object", "properties": {
        "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
        "category": {"type": "string", "enum": ["code", "security", "environment", "sandbox", "dependency", "unverified", "informational"]},
        "detail": {"type": "string"},
    }, "required": ["severity", "category", "detail"], "additionalProperties": False}},
}, "required": ["verdict", "findings"], "additionalProperties": False}
DEVELOPER_SCHEMA = {"type": "object", "properties": {
    "summary": {"type": "string"},
    "files_changed": {"type": "array", "items": {"type": "string"}},
    "tests_claimed": {"type": "array", "items": {"type": "string"}},
}, "required": ["summary", "files_changed", "tests_claimed"], "additionalProperties": False}

class CodexFailure(RuntimeError):
    def __init__(self, category: str, message: str, thread_id: str | None = None, reset_hint: str | None = None):
        super().__init__(message)
        self.category, self.thread_id, self.reset_hint = category, thread_id, reset_hint


def classify_failure(output: str, thread_id: str | None = None) -> CodexFailure:
    lowered = output.lower()
    if any(s in lowered for s in ("usage limit", "rate limit", "rate_limited", "quota exceeded", "too many requests", "limit reached")):
        match = re.search(r"(?:try again|resets?|available again)\s+(?:at|after|in)\s+[^\n.]{1,100}", output, re.I)
        return CodexFailure("usage_limit", "Codex provider usage limit reached", thread_id, match.group(0) if match else None)
    if any(s in lowered for s in ("not logged in", "login required", "authentication required", "unauthorized", "401 unauthorized")):
        return CodexFailure("authentication_required", "Codex authentication is required", thread_id)
    return CodexFailure("execution_failed", "Codex execution failed", thread_id)


def run_codex(
    *, cwd: Path, prompt: str, role: str, data_dir: Path,
    emit: Callable[[str, str, str | None], None],
    cancel_event: threading.Event | None = None,
    schema: dict[str, Any] | None = None,
    resume_thread: str | None = None,
    timeout: int = 300,
    model: str | None = None,
) -> tuple[dict[str, Any] | None, str | None, ProcessResult]:
    binary = shutil.which("codex")
    if not binary:
        raise CodexFailure("unavailable", "Codex CLI is unavailable")
    from app.execution_security import require_secure_agent
    try:
        require_secure_agent(role, cwd)
    except (RuntimeError, ValueError) as exc:
        raise CodexFailure("isolation_unavailable", str(exc)) from exc
    data_dir.mkdir(parents=True, exist_ok=True)
    execution_id = str(uuid.uuid4())
    schema_path = data_dir / f"schema-{execution_id}.json"
    output_path = data_dir / f"answer-{execution_id}.json"
    if schema:
        schema_path.write_text(json.dumps(schema))
        schema_path.chmod(0o600)
    args = [binary, "exec"]
    if resume_thread:
        args += ["resume", "-c", 'sandbox_mode="workspace-write"' if role == "codex_developer" else 'sandbox_mode="read-only"', resume_thread]
    else:
        args += ["--sandbox", "workspace-write" if role == "codex_developer" else "read-only", "-C", str(cwd)]
    args += ["--json"]
    if model:
        args += ["--model", model]
    if schema:
        args += ["--output-schema", str(schema_path), "--output-last-message", str(output_path)]
    args += [prompt]
    environment = {"HOME": str(Path.home()), "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    for key in ("CODEX_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY"):
        if os.environ.get(key):
            environment[key] = os.environ[key]
    thread_id: str | None = resume_thread
    pending = ""
    def on_output(channel: str, chunk: str) -> None:
        nonlocal thread_id, pending
        if channel == "stderr":
            emit("stderr", chunk, thread_id)
            return
        pending += chunk
        while "\n" in pending:
            line, pending = pending.split("\n", 1)
            if not line:
                continue
            try:
                value = json.loads(line)
                if value.get("type") == "thread.started" and value.get("thread_id"):
                    thread_id = str(value["thread_id"])
                emit(str(value.get("type", "event")), line, thread_id)
            except json.JSONDecodeError:
                emit("stdout", line, thread_id)
    try:
        result = asyncio.run(run_process(args, cwd=cwd, timeout=timeout, cancel_event=cancel_event,
            on_output=on_output, secrets=[os.environ.get("DEVORCH_TOKEN", ""), os.environ.get("OPENAI_API_KEY", "")],
            extra_env=environment, output_limit=100000, isolation="none", network=True))
        if pending:
            emit("stdout", pending, thread_id)
        if result.cancelled:
            raise CodexFailure("cancelled", "Codex execution cancelled", thread_id)
        if result.timed_out:
            raise CodexFailure("timeout", "Codex execution timed out", thread_id)
        if result.returncode != 0:
            raise classify_failure(result.stdout + "\n" + result.stderr, thread_id)
        parsed = None
        if schema:
            try:
                parsed = json.loads(output_path.read_text())
            except (OSError, json.JSONDecodeError) as exc:
                raise CodexFailure("invalid_output", "Codex returned invalid structured output", thread_id) from exc
        return parsed, thread_id, result
    finally:
        schema_path.unlink(missing_ok=True)
        output_path.unlink(missing_ok=True)
