"""Local stdio MCP bridge. No repository or shell access is exposed."""
from __future__ import annotations

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

BASE = os.environ.get("DEVORCH_URL", "http://127.0.0.1:7860").rstrip("/")
TOKEN = os.environ.get("DEVORCH_TOKEN", "")
WRITE_ENABLED = os.environ.get("DEVORCH_MCP_WRITES", "false").lower() == "true"
if not (BASE.startswith("http://127.0.0.1:") or BASE.startswith("http://localhost:")):
    raise RuntimeError("MCP bridge requires a loopback backend URL")

mcp = MCPServer("DevOrchestrator AI")


def valid_id(value: str) -> str:
    try:
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ToolError("Invalid UUID") from exc


def api(method: str, path: str, payload: dict | None = None) -> object:
    if not TOKEN:
        raise ToolError("DEVORCH_TOKEN is required")
    if not path.startswith("/api/") or ".." in path:
        raise ToolError("Invalid API path")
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
    """Get a registered project by numeric ID."""
    return api("GET", f"/api/projects/{valid_id(project_id)}")


@mcp.tool()
def list_tasks() -> object:
    """List workflows and their tasks."""
    return api("GET", "/api/workflows")


@mcp.tool()
def get_task_status(workflow_id: str) -> object:
    """Get a workflow's current status and task state."""
    return api("GET", f"/api/workflows/{valid_id(workflow_id)}")


@mcp.tool()
def get_development_report(workflow_id: str) -> object:
    """Get persisted evidence and final report for a workflow."""
    return api("GET", f"/api/workflows/{valid_id(workflow_id)}/report")


@mcp.tool()
def get_project_diff(workflow_id: str) -> object:
    """Get the recorded Git diff for a workflow."""
    return api("GET", f"/api/workflows/{valid_id(workflow_id)}/diff")


@mcp.tool()
def get_execution_events(workflow_id: str) -> object:
    """Get recorded workflow events, including review and test evidence."""
    return api("GET", f"/api/workflows/{valid_id(workflow_id)}/events")


@mcp.tool()
def list_approval_requests() -> object:
    """List pending approval requests."""
    return api("GET", "/api/approvals")


def submit_development_goal(project_id: str, goal: str, mode: str = "mock") -> object:
    """Submit a development goal when bridge writes are enabled."""
    writable()
    if not goal.strip() or len(goal) > 20000:
        raise ToolError("Goal must contain 1 to 20000 characters")
    if mode not in ("mock", "codex"):
        raise ToolError("Unsupported mode")
    return api("POST", "/api/workflows", {"project_id": valid_id(project_id), "goal": goal, "mode": mode})


def request_task_cancellation(workflow_id: str) -> object:
    """Request cancellation when bridge writes are enabled."""
    writable()
    return api("POST", f"/api/workflows/{valid_id(workflow_id)}/cancel", {})


if WRITE_ENABLED:
    mcp.tool()(submit_development_goal)
    mcp.tool()(request_task_cancellation)


if __name__ == "__main__":
    mcp.run(transport="stdio")
