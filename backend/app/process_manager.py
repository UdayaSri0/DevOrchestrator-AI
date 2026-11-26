"""Bounded subprocess execution with optional Linux filesystem/network isolation.

Callers must request ``isolation='required'`` for repository-controlled code.
A worktree is a change boundary, not an execution sandbox.
"""
from __future__ import annotations

import asyncio
import inspect
import os
import shutil
import signal
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Awaitable, Callable, Literal, Mapping, Sequence

EventSink = Callable[[str, str], None | Awaitable[None]]
Status = Literal["succeeded", "failed", "timed_out", "cancelled"]


@dataclass(frozen=True)
class ProcessResult:
    args: tuple[str, ...]
    exit_code: int | None
    status: Status
    stdout: str
    stderr: str
    truncated: bool
    isolated: bool
    duration_seconds: float
    execution_id: str

    @property
    def returncode(self) -> int | None:
        return self.exit_code

    @property
    def timed_out(self) -> bool:
        return self.status == "timed_out"

    @property
    def cancelled(self) -> bool:
        return self.status == "cancelled"


class IsolationUnavailable(RuntimeError):
    """Raised before execution when required isolation cannot be established."""


class _Redactor:
    def __init__(self, secrets: Sequence[str]):
        self.secrets = sorted({s for s in secrets if s}, key=len, reverse=True)
        self.pending = ""
        self.tail = max((len(s) for s in self.secrets), default=1) - 1

    def feed(self, chunk: str, *, final: bool = False) -> str:
        self.pending += chunk
        if final:
            raw, self.pending = self.pending, ""
        elif len(self.pending) <= self.tail:
            return ""
        else:
            raw, self.pending = self.pending[:-self.tail], self.pending[-self.tail:]
        # A candidate secret may start in the emitted prefix and end in the
        # retained tail. Keep any such prefix until the next read.
        if not final and self.secrets:
            for secret in self.secrets:
                for count in range(1, min(len(secret), len(raw)) + 1):
                    if raw.endswith(secret[:count]):
                        self.pending = raw[-count:] + self.pending
                        raw = raw[:-count]
                        break
        for secret in self.secrets:
            raw = raw.replace(secret, "[REDACTED]")
        return raw


def _minimal_env(extra: Mapping[str, str] | None, *, isolated: bool) -> dict[str, str]:
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1", "HOME": "/tmp" if isolated else "/nonexistent"}
    for key, value in (extra or {}).items():
        if not key.isidentifier() or "\x00" in value:
            raise ValueError("Invalid environment override")
        env[key] = value
    return env


def _bwrap_args(cwd: Path, args: Sequence[str], *, network: bool, writable_paths: Sequence[str | Path]) -> list[str]:
    executable = shutil.which("bwrap")
    if not executable or os.name != "posix":
        raise IsolationUnavailable("bubblewrap is unavailable")
    command = [executable, "--die-with-parent", "--new-session", "--unshare-user", "--unshare-pid", "--unshare-ipc", "--unshare-uts", "--unshare-cgroup"]
    if not network:
        command.append("--unshare-net")
    for system in ("/usr", "/bin", "/lib", "/lib64"):
        if Path(system).exists():
            command.extend(("--ro-bind", system, system))
    command.extend(("--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--dir", "/home", "--ro-bind", str(cwd), "/workspace"))
    for entry in writable_paths:
        target = Path(entry).expanduser().resolve(strict=True)
        if not target.is_relative_to(cwd):
            raise ValueError("Writable path escapes the controlled directory")
        relative = target.relative_to(cwd)
        command.extend(("--bind", str(target), str(Path("/workspace") / relative)))
    command.extend(("--chdir", "/workspace", "--setenv", "HOME", "/tmp", "--"))
    command.extend(args)
    return command


async def run_process(
    args: Sequence[str],
    *,
    cwd: str | Path,
    timeout: float = 120,
    cancel_event: asyncio.Event | threading.Event | None = None,
    on_output: EventSink | None = None,
    secrets: Sequence[str] = (),
    extra_env: Mapping[str, str] | None = None,
    output_limit: int = 20_000,
    isolation: Literal["none", "required"] = "none",
    writable_paths: Sequence[str | Path] = (),
    network: bool = False,
    grace_seconds: float = 2,
) -> ProcessResult:
    """Run one argument-array command and return actual exit status and bounded output.

    ``required`` binds ``cwd`` read-only at /workspace, a temporary /tmp,
    and read-only system executables. The network namespace is separate by
    default. If bubblewrap cannot start, execution fails without retrying on
    the unrestricted host.
    """
    if not args or not all(isinstance(a, str) and a and "\x00" not in a for a in args):
        raise ValueError("args must be nonempty strings without NUL bytes")
    if timeout <= 0 or output_limit < 0 or grace_seconds < 0:
        raise ValueError("Invalid process limits")
    directory = Path(cwd).expanduser().resolve(strict=True)
    if not directory.is_dir():
        raise ValueError("cwd must be a directory")
    isolated = isolation == "required"
    actual_args = _bwrap_args(directory, args, network=network, writable_paths=writable_paths) if isolated else list(args)
    env = _minimal_env(extra_env, isolated=isolated)
    loop = asyncio.get_running_loop()
    started = loop.time()
    execution_id = str(uuid.uuid4())
    try:
        proc = await asyncio.create_subprocess_exec(*actual_args, cwd=directory, env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, start_new_session=True)
    except OSError as exc:
        if isolated:
            raise IsolationUnavailable(f"Cannot start isolated process: {exc.strerror}") from exc
        raise
    remaining = {"stdout": output_limit, "stderr": output_limit}
    parts: dict[str, list[str]] = {"stdout": [], "stderr": []}
    truncated = False

    async def read_stream(name: str, stream: asyncio.StreamReader) -> None:
        nonlocal truncated
        redactor = _Redactor(secrets)
        async def emit(value: str) -> None:
            nonlocal truncated
            if not value:
                return
            room = remaining[name]
            clipped = value[:room]
            if len(clipped) < len(value):
                truncated = True
            remaining[name] -= len(clipped)
            if clipped:
                parts[name].append(clipped)
                if on_output:
                    outcome = on_output(name, clipped)
                    if inspect.isawaitable(outcome):
                        await outcome
        while chunk := await stream.read(4096):
            await emit(redactor.feed(chunk.decode("utf-8", errors="replace")))
        await emit(redactor.feed("", final=True))

    readers = [asyncio.create_task(read_stream("stdout", proc.stdout)), asyncio.create_task(read_stream("stderr", proc.stderr))]
    waiter = asyncio.create_task(proc.wait())
    async def await_cancellation() -> None:
        while not cancel_event.is_set():
            await asyncio.sleep(0.05)
    cancelled_wait = asyncio.create_task(await_cancellation()) if cancel_event else None
    status: Status = "failed"
    try:
        waits = {waiter} | ({cancelled_wait} if cancelled_wait else set())
        done, _ = await asyncio.wait(waits, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
        if cancelled_wait and cancelled_wait in done and cancel_event.is_set():
            status = "cancelled"
        elif waiter in done:
            status = "succeeded" if proc.returncode == 0 else "failed"
        else:
            status = "timed_out"
        if status in ("cancelled", "timed_out"):
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                await asyncio.wait_for(waiter, timeout=grace_seconds)
            except asyncio.TimeoutError:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                await waiter
        await asyncio.gather(*readers)
    except BaseException:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await proc.wait()
        await asyncio.gather(*readers, return_exceptions=True)
        raise
    finally:
        if cancelled_wait:
            cancelled_wait.cancel()
    if isolated and proc.returncode != 0 and "bwrap:" in "".join(parts["stderr"]):
        raise IsolationUnavailable("bubblewrap could not establish required isolation")
    return ProcessResult(tuple(args), proc.returncode, status, "".join(parts["stdout"]), "".join(parts["stderr"]), truncated, isolated, loop.time() - started, execution_id)
