"""Narrow local stdio MCP bridge backed by the authenticated REST API."""
from __future__ import annotations

import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import UUID

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

BASE = os.environ.get("DEVORCH_URL", "http://127.0.0.1:8000").rstrip("/")
TOKEN = os.environ.get("DEVORCH_TOKEN", "")
WRITE_ENABLED = os.environ.get("DEVORCH_MCP_WRITES", "false").lower() == "true"
parsed = urlsplit(BASE)
if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"} or not parsed.port or parsed.path or parsed.query or parsed.fragment:
    raise RuntimeError("MCP bridge requires a plain loopback backend URL")

mcp = MCPServer("DevOrchestrator AI")


def valid_id(value: str) -> str:
    try:
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ToolError("Invalid UUID") from exc


def api(method: str, path: str, payload: dict | None = None) -> object:
    if not TOKEN:
        raise ToolError("DEVORCH_TOKEN is required")
    if method not in {"GET", "POST"} or not path.startswith("/api/") or ".." in path or "?" in path or "#" in path:
        raise ToolError("Invalid API request")
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request(BASE + path, data=data, method=method,
                  headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=20) as response:
            return json.load(response)
    except HTTPError as exc:
        raise ToolError(f"Backend returned HTTP {exc.code}") from exc
    except URLError as exc:
        raise ToolError("Local backend unavailable") from exc


def writable() -> None:
    if not WRITE_ENABLED:
        raise ToolError("Write tools are disabled; set DEVORCH_MCP_WRITES=true explicitly")


@mcp.tool()
def list_projects() -> object:
    """List registered projects."""
    return api("GET", "/api/projects")


@mcp.tool()
def get_project_context(project_id: str) -> object:
    """Read one registered project."""
    return api("GET", f"/api/projects/{valid_id(project_id)}")


@mcp.tool()
def get_repository_status(project_id: str) -> object:
    """Read branch, commit, and dirty status of a registered repository."""
    return api("GET", f"/api/projects/{valid_id(project_id)}/repository-status")


@mcp.tool()
def list_tasks() -> object:
    """List workflows (legacy name)."""
    return api("GET", "/api/workflows")


@mcp.tool()
def list_workflows() -> object:
    """List workflows and their current states."""
    return api("GET", "/api/workflows")


@mcp.tool()
def get_task_status(workflow_id: str) -> object:
    """Read workflow status (legacy name)."""
    return api("GET", f"/api/workflows/{valid_id(workflow_id)}")


@mcp.tool()
def get_workflow_status(workflow_id: str) -> object:
    """Read workflow state, iteration, and result metadata."""
    return get_task_status(workflow_id)


@mcp.tool()
def get_task_result(workflow_id: str) -> object:
    """Read the persisted workflow report and result evidence."""
    return api("GET", f"/api/workflows/{valid_id(workflow_id)}/report")


@mcp.tool()
def get_development_report(workflow_id: str) -> object:
    """Read the final development report."""
    return get_task_result(workflow_id)


@mcp.tool()
def get_project_diff(workflow_id: str) -> object:
    """Read the actual Git diff from the isolated worktree."""
    return api("GET", f"/api/workflows/{valid_id(workflow_id)}/diff")


@mcp.tool()
def get_review_findings(workflow_id: str) -> object:
    """Read persisted reviewer findings."""
    return api("GET", f"/api/workflows/{valid_id(workflow_id)}/findings")


@mcp.tool()
def get_test_results(workflow_id: str) -> object:
    """Read actual validation commands, output, and exit codes."""
    return api("GET", f"/api/workflows/{valid_id(workflow_id)}/validation")


@mcp.tool()
def get_execution_events(workflow_id: str) -> object:
    """Read recorded workflow events (legacy name)."""
    return api("GET", f"/api/workflows/{valid_id(workflow_id)}/events")


@mcp.tool()
def get_agent_messages(workflow_id: str) -> object:
    """Read persisted agent communication for one workflow."""
    return api("GET", f"/api/workflows/{valid_id(workflow_id)}/messages")


@mcp.tool()
def list_approval_requests() -> object:
    """List approval requests; clients should inspect their state."""
    return api("GET", "/api/approvals")


@mcp.tool()
def get_execution_security_status() -> object:
    """Read effective real-agent execution policy and outstanding boundaries."""
    return api("GET", "/api/execution-security/status")


@mcp.tool()
def get_provider_capabilities() -> object:
    """Read provider availability, authentication and verified execution capabilities."""
    return api("GET", "/api/providers/capabilities")


@mcp.tool()
def get_project_mailbox(project_id: str) -> object:
    """Read persistent development communication for a registered project."""
    return api("GET", f"/api/projects/{valid_id(project_id)}/mailbox")


@mcp.tool()
def get_mailbox_export(project_id: str, format: str = "json") -> object:
    """Export the project mailbox as structured JSON or Markdown."""
    if format not in {"json", "markdown"}:
        raise ToolError("Format must be json or markdown")
    return api("GET", f"/api/projects/{valid_id(project_id)}/mailbox/export-{format}")


def submit_development_goal(project_id: str, goal: str, mode: str = "mock") -> object:
    """Submit a goal, which still requires backend approval before execution."""
    writable()
    if not goal.strip() or len(goal) > 10000:
        raise ToolError("Goal must contain 1 to 10000 characters")
    if mode not in ("mock", "codex"):
        raise ToolError("Unsupported mode")
    return api("POST", "/api/workflows", {"project_id": valid_id(project_id), "goal": goal, "mode": mode})


def submit_mailbox_message(project_id: str, sender: str, recipient: str, message_type: str,
                           payload: dict, correlation_id: str, idempotency_key: str,
                           workflow_id: str | None = None) -> object:
    """Store a scoped communication request; this never launches a workflow."""
    writable()
    if message_type not in {"development_request", "agent_result", "review_request", "review_feedback", "validation_report", "security_blocker", "approval_request", "workflow_completion"}:
        raise ToolError("Unsupported mailbox message type")
    return api("POST", "/api/mailbox", {"project_id": valid_id(project_id),
        "workflow_id": valid_id(workflow_id) if workflow_id else None,
        "sender": sender, "recipient": recipient, "message_type": message_type,
        "payload": payload, "correlation_id": correlation_id, "idempotency_key": idempotency_key})


def submit_review_feedback(workflow_id: str, text: str) -> object:
    """Submit additional review feedback at a safe workflow boundary."""
    writable()
    if not text.strip() or len(text) > 10000:
        raise ToolError("Feedback must contain 1 to 10000 characters")
    return api("POST", f"/api/workflows/{valid_id(workflow_id)}/feedback", {"text": text})


def request_task_retry(workflow_id: str) -> object:
    """Request a retry; backend state and approval checks still apply."""
    writable()
    return api("POST", f"/api/workflows/{valid_id(workflow_id)}/retry", {})


def continue_after_usage_limit(workflow_id: str) -> object:
    """Manually resume a waiting workflow; backend preserves its prior evidence."""
    writable()
    return api("POST", f"/api/workflows/{valid_id(workflow_id)}/continue", {})


def request_review_recheck(workflow_id: str) -> object:
    """Revalidate and rereview a preserved worktree without developer replay."""
    writable()
    return api("POST", f"/api/workflows/{valid_id(workflow_id)}/recheck", {})


def request_task_cancellation(workflow_id: str) -> object:
    """Request cancellation when bridge writes are enabled."""
    writable()
    return api("POST", f"/api/workflows/{valid_id(workflow_id)}/cancel", {})


if WRITE_ENABLED:
    for tool in (submit_development_goal, submit_review_feedback, request_task_retry,
                 continue_after_usage_limit, request_review_recheck, request_task_cancellation,
                 submit_mailbox_message):
        mcp.tool()(tool)


if __name__ == "__main__":
    mcp.run(transport="stdio")
