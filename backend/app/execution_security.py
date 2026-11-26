"""Fail-closed policy for agent execution boundaries.

Codex's native sandbox currently does not meet this application's host-read
policy. An outer sandbox must separate authentication from generated commands
before this policy can enable real execution.
"""
from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

POLICY_REVISION = "phase2d-host-read-and-auth-separation-v1"
BLOCKER = (
    "Real Codex execution is blocked: native sandbox commands can read unrelated "
    "host files, and no verified outer boundary separates ChatGPT authentication "
    "from agent-controlled commands"
)


def _identity(path: str | None) -> str:
    if not path:
        return "missing"
    target = Path(path).resolve()
    try:
        stat = target.stat()
    except OSError:
        return "missing"
    return f"{target}:{stat.st_dev}:{stat.st_ino}:{stat.st_size}:{stat.st_mtime_ns}"


def security_status() -> dict[str, object]:
    codex = shutil.which("codex")
    bwrap = shutil.which("bwrap")
    config_root = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex")))
    fingerprint = hashlib.sha256(
        "|".join((POLICY_REVISION, _identity(codex), _identity(bwrap),
                  _identity(str(config_root / "config.toml")),
                  _identity(str(config_root / "requirements.toml")))).encode()
    ).hexdigest()
    return {
        "enabled": False,
        "mechanism": "none_verified_for_real_codex",
        "codex_available": bool(codex),
        "bubblewrap_available": bool(bwrap),
        "fingerprint": fingerprint,
        "reason": BLOCKER,
        "verified_boundaries": ["bubblewrap_validation", "codex_read_only_write_denial"],
        "unverified_boundaries": ["host_read_restriction", "credential_separation", "private_agent_tmp", "agent_network_separation"],
    }


def require_secure_agent(role: str, workspace: Path) -> None:
    if role not in {"project_manager", "codex_developer", "independent_code_reviewer"}:
        raise ValueError("Unknown Codex agent role")
    if not workspace.is_dir() or workspace.is_symlink():
        raise ValueError("Approved workspace is unavailable")
    raise RuntimeError(BLOCKER)
