"""Local-first DevOrchestrator API. All execution evidence is persisted in SQLite."""
from __future__ import annotations

import asyncio
import hmac
import hashlib
import json
import os
import re
import secrets
import shlex
import shutil
import sqlite3
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

DATA = Path(os.environ.get("DEVORCH_DATA_DIR", str(Path.home() / ".local/share/devorchestrator-ai"))).expanduser()
DB = DATA / "devorchestrator.sqlite3"
TOKEN_FILE = DATA / "api-token"
DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
DATA.chmod(0o700)
if not os.environ.get("DEVORCH_TOKEN") and not TOKEN_FILE.exists():
    TOKEN_FILE.write_text(secrets.token_urlsafe(32))
    TOKEN_FILE.chmod(0o600)
TOKEN = os.environ.get("DEVORCH_TOKEN") or TOKEN_FILE.read_text().strip()
DB_LOCK = threading.RLock()
RUN_CANCEL: dict[str, threading.Event] = {}
MAX_ACTIVE = 2
app = FastAPI(title="DevOrchestrator AI", version="0.1.0-preview")
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:7860", "http://localhost:5173", "http://127.0.0.1:5173"], allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])
FRONTEND_DIST = Path(os.environ.get("DEVORCH_FRONTEND_DIST", str(Path(__file__).resolve().parents[2] / "frontend/dist"))).resolve() if os.environ.get("DEVORCH_FRONTEND_DIST") else None


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def db():
    connection = sqlite3.connect(DB, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


def init_db():
    with DB_LOCK, db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,path TEXT NOT NULL UNIQUE,branch TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS workflows(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),goal TEXT NOT NULL,mode TEXT NOT NULL,state TEXT NOT NULL,iteration INTEGER NOT NULL DEFAULT 0,worktree TEXT,base_commit TEXT,report TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,workflow_id TEXT NOT NULL REFERENCES workflows(id),kind TEXT NOT NULL,detail TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS approvals(id TEXT PRIMARY KEY,workflow_id TEXT NOT NULL REFERENCES workflows(id),scope TEXT NOT NULL,state TEXT NOT NULL,created_at TEXT NOT NULL,resolved_at TEXT);
        CREATE TABLE IF NOT EXISTS validation(id INTEGER PRIMARY KEY AUTOINCREMENT,workflow_id TEXT NOT NULL REFERENCES workflows(id),command TEXT NOT NULL,exit_code INTEGER,output TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS findings(id INTEGER PRIMARY KEY AUTOINCREMENT,workflow_id TEXT NOT NULL REFERENCES workflows(id),severity TEXT NOT NULL,detail TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY,applied_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS agent_sessions(id TEXT PRIMARY KEY,workflow_id TEXT NOT NULL REFERENCES workflows(id),agent_id TEXT NOT NULL,provider TEXT NOT NULL,thread_id TEXT,status TEXT NOT NULL,started_at TEXT NOT NULL,ended_at TEXT);
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT,workflow_id TEXT NOT NULL REFERENCES workflows(id),sender TEXT NOT NULL,recipient TEXT NOT NULL,kind TEXT NOT NULL,content TEXT NOT NULL,execution_id TEXT,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS provider_limits(provider TEXT PRIMARY KEY,blocked_at TEXT NOT NULL,reset_hint TEXT);
        CREATE TABLE IF NOT EXISTS mailbox(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),workflow_id TEXT REFERENCES workflows(id),sender TEXT NOT NULL,recipient TEXT NOT NULL,message_type TEXT NOT NULL,created_at TEXT NOT NULL,payload_json TEXT NOT NULL,status TEXT NOT NULL,correlation_id TEXT NOT NULL,idempotency_key TEXT NOT NULL,UNIQUE(project_id,idempotency_key));
        """)
        columns = {row[1] for row in c.execute("PRAGMA table_info(events)")}
        for name in ("agent_id", "execution_id"):
            if name not in columns:
                c.execute(f"ALTER TABLE events ADD COLUMN {name} TEXT")
        columns = {row[1] for row in c.execute("PRAGMA table_info(workflows)")}
        for name, ddl in (("plan_json", "TEXT"), ("plan_session_id", "TEXT"), ("instructions", "TEXT"), ("started_at", "TEXT")):
            if name not in columns:
                c.execute(f"ALTER TABLE workflows ADD COLUMN {name} {ddl}")
        finding_columns = {row[1] for row in c.execute("PRAGMA table_info(findings)")}
        if "category" not in finding_columns:
            c.execute("ALTER TABLE findings ADD COLUMN category TEXT NOT NULL DEFAULT 'code'")
        for table in ("validation", "findings"):
            columns = {row[1] for row in c.execute(f"PRAGMA table_info({table})")}
            if "candidate_hash" not in columns:
                c.execute(f"ALTER TABLE {table} ADD COLUMN candidate_hash TEXT")
        c.execute("INSERT OR IGNORE INTO schema_migrations VALUES(2,?)", (now(),))
        c.execute("UPDATE workflows SET state='blocked',updated_at=? WHERE state IN ('implementing','reviewing','testing','repairing')", (now(),))
    DB.chmod(0o600)
init_db()


def auth(authorization: str | None = Header(default=None)):
    if not authorization or not hmac.compare_digest(authorization, f"Bearer {TOKEN}"):
        raise HTTPException(401, "Bearer token required")


def query(sql: str, params=(), one=False):
    with DB_LOCK, db() as c:
        rows = c.execute(sql, params).fetchall()
    data = [dict(r) for r in rows]
    return (data[0] if data else None) if one else data


def execute(sql: str, params=()):
    with DB_LOCK, db() as c:
        c.execute(sql, params)


def redact(value: str) -> str:
    if TOKEN:
        value = value.replace(TOKEN, "[REDACTED]")
    value = re.sub(r"\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9_]{20,})\b", "[REDACTED]", value)
    return value[:20000]


def event(wid: str, kind: str, detail: str, agent_id: str | None = None, execution_id: str | None = None):
    execute("INSERT INTO events(workflow_id,kind,detail,created_at,agent_id,execution_id) VALUES(?,?,?,?,?,?)", (wid, kind, redact(detail), now(), agent_id, execution_id))


def message(wid: str, sender: str, recipient: str, kind: str, content: str, execution_id: str | None = None):
    execute("INSERT INTO messages(workflow_id,sender,recipient,kind,content,execution_id,created_at) VALUES(?,?,?,?,?,?,?)", (wid, sender, recipient, kind, redact(content), execution_id, now()))
    event(wid, "message", f"{sender} → {recipient}: {kind}", sender, execution_id)


def transition(wid: str, state: str, detail: str = ""):
    execute("UPDATE workflows SET state=?,updated_at=? WHERE id=?", (state, now(), wid))
    event(wid, "state", f"{state}: {detail}" if detail else state)


class ProjectInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    path: str
    branch: str | None = None


class WorkflowInput(BaseModel):
    project_id: str
    goal: str = Field(min_length=3, max_length=10000)
    mode: Literal["mock", "codex"] = "mock"


class MailboxInput(BaseModel):
    project_id: str
    workflow_id: str | None = None
    sender: str = Field(min_length=1, max_length=120)
    recipient: str = Field(min_length=1, max_length=120)
    message_type: Literal["development_request", "agent_result", "review_request", "review_feedback", "validation_report", "security_blocker", "approval_request", "workflow_completion"]
    payload: dict
    correlation_id: str = Field(min_length=1, max_length=120)
    idempotency_key: str = Field(min_length=1, max_length=120)


class InstructionInput(BaseModel):
    text: str = Field(min_length=1, max_length=10000)


def require_workflow(wid: str):
    item = query("SELECT * FROM workflows WHERE id=?", (wid,), True)
    if not item:
        raise HTTPException(404, "Workflow not found")
    return item


@app.get("/api/health")
def health(_: None = Depends(auth)):
    return {"status": "ok", "version": "0.1.0", "codex_available": shutil.which("codex") is not None}


@app.get("/api/execution-security/status")
def execution_security_status(_: None = Depends(auth)):
    from app.execution_security import security_status
    return security_status()


@app.get("/api/providers/capabilities")
def provider_capabilities(_: None = Depends(auth)):
    from app.execution_security import security_status
    security = security_status()
    codex = codex_status()
    return [{"provider": "codex_cli", "available": codex["available"],
        "authenticated": codex["authenticated"], "workspace_read_isolation": False,
        "workspace_write_isolation": False, "network_isolation": False,
        "credential_isolation": False, "cancellation": True,
        "supported_roles": ["project_manager", "codex_developer", "independent_code_reviewer"],
        "execution_enabled": False, "verification_timestamp": None,
        "configuration_fingerprint": security["fingerprint"],
        "blocking_reason": security["reason"]}]


@app.get("/")
def api_root():
    index = FRONTEND_DIST / "index.html" if FRONTEND_DIST else None
    if index and index.is_file():
        return FileResponse(index)
    return {"service": "DevOrchestrator AI API", "dashboard": f"http://127.0.0.1:{os.environ.get('DEVORCH_PORT', '7860')}", "health": "/api/health/public"}


@app.get("/api/health/public")
def public_health():
    return {"status": "ok", "service": "api"}


@app.get("/api/codex/status")
def codex_status(_: None = Depends(auth)):
    binary = shutil.which("codex")
    if not binary:
        return {"available": False, "authenticated": False, "version": None, "status": "unavailable", "provider": "codex_cli", "authentication_method": "ChatGPT subscription login", "api_key_required": False, "paid_api_enabled": False}
    try:
        version = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=10)
        status = subprocess.run([binary, "login", "status"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return {"available": True, "authenticated": False, "version": None, "status": "status_check_failed", "provider": "codex_cli", "api_key_required": False, "paid_api_enabled": False}
    limit = query("SELECT * FROM provider_limits WHERE provider='codex'", one=True)
    authenticated = status.returncode == 0
    return {"available": True, "authenticated": authenticated, "version": version.stdout.strip() if version.returncode == 0 else None,
            "status": "rate_limited" if limit else "authenticated" if status.returncode == 0 else "authentication_required",
            "authentication_method": "ChatGPT subscription login", "api_key_required": False,
            "paid_api_enabled": False, "execution_enabled": False,
            "execution_restrictions": "Real agent execution is blocked by the security policy.",
            "reset_hint": limit["reset_hint"] if limit else None}


@app.post("/api/codex/login")
def codex_login(_: None = Depends(auth)):
    binary = shutil.which("codex")
    if not binary:
        raise HTTPException(503, "Codex CLI is unavailable")
    try:
        process = subprocess.Popen([binary, "login"], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(Path.home())})
    except OSError as exc:
        raise HTTPException(503, "Could not start the official Codex login flow") from exc
    return {"started": True, "pid": process.pid, "method": "official_codex_login",
            "message": "Complete sign-in in the Codex browser flow, then refresh authentication status."}


@app.get("/api/projects")
def projects(_: None = Depends(auth)):
    return query("SELECT * FROM projects ORDER BY created_at DESC")


@app.get("/api/projects/{pid}")
def project(pid: str, _: None = Depends(auth)):
    result = query("SELECT * FROM projects WHERE id=?", (pid,), True)
    if not result:
        raise HTTPException(404, "Project not found")
    return result


@app.get("/api/projects/{pid}/repository-status")
def repository_status(pid: str, _: None = Depends(auth)):
    p = project(pid)
    path = Path(p["path"])
    branch = git(path, "branch", "--show-current")
    head = git(path, "rev-parse", "HEAD")
    dirty = git(path, "status", "--porcelain")
    if any(x.returncode for x in (branch, head, dirty)):
        raise HTTPException(409, "Repository unavailable")
    return {"branch": branch.stdout.strip(), "head": head.stdout.strip(), "dirty": bool(dirty.stdout.strip())}


@app.post("/api/projects", status_code=201)
def add_project(item: ProjectInput, _: None = Depends(auth)):
    path = Path(item.path).expanduser().resolve(strict=True)
    if not path.is_dir():
        raise HTTPException(400, "Repository path must be a directory")
    p = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=10)
    if p.returncode or Path(p.stdout.strip()).resolve() != path:
        raise HTTPException(400, "Path must be a Git repository root")
    branch = item.branch or subprocess.run(["git", "-C", str(path), "branch", "--show-current"], capture_output=True, text=True, timeout=10).stdout.strip()
    if not branch or branch.startswith("-") or not branch.replace("-", "").replace("_", "").replace("/", "").replace(".", "").isalnum():
        raise HTTPException(400, "Invalid branch")
    check = subprocess.run(["git", "-C", str(path), "rev-parse", "--verify", f"refs/heads/{branch}"], capture_output=True, timeout=10)
    if check.returncode:
        raise HTTPException(400, "Branch does not exist locally")
    pid = str(uuid.uuid4())
    try:
        execute("INSERT INTO projects VALUES(?,?,?,?,?)", (pid, item.name, str(path), branch, now()))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Repository already registered")
    return project(pid)


@app.get("/api/workflows")
def workflows(_: None = Depends(auth)):
    return query("SELECT * FROM workflows ORDER BY created_at DESC")


@app.post("/api/workflows", status_code=201)
def add_workflow(item: WorkflowInput, _: None = Depends(auth)):
    if item.mode == "codex" and query("SELECT * FROM provider_limits WHERE provider='codex'", one=True):
        raise HTTPException(429, "Codex usage limit is active; manual continuation required")
    if item.mode == "codex":
        from app.execution_security import security_status
        status = security_status()
        if not status["enabled"]:
            raise HTTPException(503, status["reason"])
    p = project(item.project_id)
    wid = str(uuid.uuid4())
    base = subprocess.run(["git", "-C", p["path"], "rev-parse", p["branch"]], capture_output=True, text=True, timeout=10)
    if base.returncode:
        raise HTTPException(400, "Configured branch is unavailable")
    ts = now()
    state = "planning" if item.mode == "codex" else "awaiting_approval"
    execute("INSERT INTO workflows(id,project_id,goal,mode,state,base_commit,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)", (wid, p["id"], item.goal, item.mode, state, base.stdout.strip(), ts, ts))
    scope = f"Execute {item.mode} workflow in isolated worktree for {p['path']} at {base.stdout.strip()}"
    if item.mode == "mock":
        fixture_at_base = subprocess.run(["git", "-C", p["path"], "show", f"{base.stdout.strip()}:.devorchestrator-mock.json"], capture_output=True, text=True, timeout=10)
        if fixture_at_base.returncode:
            raise HTTPException(400, "Mock fixture missing at base commit")
        try:
            profile = json.loads(fixture_at_base.stdout)
            scope += "; validation: " + json.dumps(profile.get("validation", ["git diff --check"]))
        except json.JSONDecodeError:
            raise HTTPException(400, "Invalid mock fixture")
    if item.mode == "mock":
        execute("INSERT INTO approvals VALUES(?,?,?,?,?,NULL)", (str(uuid.uuid4()), wid, scope, "pending", ts))
    event(wid, "state", state)
    if item.mode == "codex":
        threading.Thread(target=plan_workflow, args=(wid,), daemon=True).start()
    return require_workflow(wid)


@app.get("/api/workflows/{wid}")
def workflow(wid: str, _: None = Depends(auth)):
    return require_workflow(wid)


@app.get("/api/workflows/{wid}/events")
def events(wid: str, after: int = 0, _: None = Depends(auth)):
    require_workflow(wid)
    return query("SELECT * FROM events WHERE workflow_id=? AND id>? ORDER BY id", (wid, after))


@app.get("/api/workflows/{wid}/stream")
async def stream(wid: str, request: Request, after: int = 0, _: None = Depends(auth)):
    require_workflow(wid)
    async def generate():
        last = after
        while not await request.is_disconnected():
            rows = query("SELECT * FROM events WHERE workflow_id=? AND id>? ORDER BY id LIMIT 100", (wid, last))
            for row in rows:
                last = row["id"]
                yield f"id: {last}\ndata: {json.dumps(row)}\n\n"
            await asyncio.sleep(0.5)
    return StreamingResponse(generate(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/api/workflows/{wid}/messages")
def messages(wid: str, _: None = Depends(auth)):
    require_workflow(wid)
    return query("SELECT * FROM messages WHERE workflow_id=? ORDER BY id", (wid,))


@app.get("/api/workflows/{wid}/sessions")
def sessions(wid: str, _: None = Depends(auth)):
    require_workflow(wid)
    return query("SELECT * FROM agent_sessions WHERE workflow_id=? ORDER BY started_at", (wid,))


@app.get("/api/workflows/{wid}/validation")
def validations(wid: str, _: None = Depends(auth)):
    require_workflow(wid)
    return query("SELECT * FROM validation WHERE workflow_id=? ORDER BY id", (wid,))


@app.get("/api/workflows/{wid}/findings")
def findings(wid: str, _: None = Depends(auth)):
    require_workflow(wid)
    return query("SELECT * FROM findings WHERE workflow_id=? ORDER BY id", (wid,))


@app.get("/api/approvals")
def approvals(_: None = Depends(auth)):
    return query("SELECT * FROM approvals ORDER BY created_at DESC")


def _mailbox_row(row: dict) -> dict:
    return {**row, "payload": json.loads(row.pop("payload_json"))}


@app.post("/api/mailbox", status_code=201)
def post_mailbox(item: MailboxInput, _: None = Depends(auth)):
    project(item.project_id)
    if item.workflow_id and require_workflow(item.workflow_id)["project_id"] != item.project_id:
        raise HTTPException(409, "Workflow belongs to another project")
    raw_payload = json.dumps(item.payload, sort_keys=True, separators=(",", ":"))
    if len(raw_payload) > 20000:
        raise HTTPException(413, "Mailbox payload is too large")
    payload_json = redact(raw_payload)
    with DB_LOCK, db() as c:
        existing = c.execute("SELECT * FROM mailbox WHERE project_id=? AND idempotency_key=?", (item.project_id, item.idempotency_key)).fetchone()
        if existing:
            row = dict(existing)
            if (row["workflow_id"], row["sender"], row["recipient"], row["message_type"], row["payload_json"], row["correlation_id"]) != (item.workflow_id, item.sender, item.recipient, item.message_type, payload_json, item.correlation_id):
                raise HTTPException(409, "Idempotency key already used for another message")
            return _mailbox_row(row)
        mid = str(uuid.uuid4())
        c.execute("INSERT INTO mailbox VALUES(?,?,?,?,?,?,?,?,?,?,?)", (mid, item.project_id, item.workflow_id, item.sender, item.recipient, item.message_type, now(), payload_json, "pending", item.correlation_id, item.idempotency_key))
        row = dict(c.execute("SELECT * FROM mailbox WHERE id=?", (mid,)).fetchone())
    return _mailbox_row(row)


@app.get("/api/mailbox")
def get_mailbox(project_id: str, workflow_id: str | None = None, after: str | None = None, limit: int = 100, _: None = Depends(auth)):
    project(project_id)
    if not 1 <= limit <= 500:
        raise HTTPException(400, "Invalid mailbox limit")
    sql = "SELECT * FROM mailbox WHERE project_id=?"
    params: list = [project_id]
    if workflow_id:
        sql += " AND workflow_id=?"
        params.append(workflow_id)
    if after:
        sql += " AND created_at>?"
        params.append(after)
    sql += " ORDER BY created_at,id LIMIT ?"
    params.append(limit)
    return [_mailbox_row(row) for row in query(sql, params)]


@app.get("/api/mailbox/export")
def export_mailbox(project_id: str, format: Literal["json", "markdown"] = "json", _: None = Depends(auth)):
    rows = get_mailbox(project_id, limit=500)
    if format == "json":
        return {"project_id": project_id, "messages": rows}
    lines = [f"# Development mailbox for {project_id}"]
    for row in rows:
        lines.extend(("", f"## {row['message_type']} · {row['id']}",
                      f"- Time: {row['created_at']}", f"- From: {row['sender']}",
                      f"- To: {row['recipient']}", f"- Status: {row['status']}",
                      f"- Correlation: {row['correlation_id']}", "", "```json",
                      json.dumps(row["payload"], indent=2), "```"))
    return {"markdown": "\n".join(lines) + "\n"}


@app.get("/api/projects/{pid}/mailbox")
def project_mailbox(pid: str, _: None = Depends(auth)):
    return get_mailbox(pid)


@app.get("/api/projects/{pid}/mailbox/export-json")
def project_mailbox_json(pid: str, _: None = Depends(auth)):
    return export_mailbox(pid, "json")


@app.get("/api/projects/{pid}/mailbox/export-markdown")
def project_mailbox_markdown(pid: str, _: None = Depends(auth)):
    return export_mailbox(pid, "markdown")


@app.get("/api/agents")
def agents(_: None = Depends(auth)):
    roles = [("Project Manager", "project_manager"), ("Software Architect", "software_architect"),
             ("Codex Developer", "codex_developer"), ("Independent Code Reviewer", "independent_code_reviewer"),
             ("Security Auditor", "security_auditor"), ("Testing and QA Agent", "testing_qa"),
             ("GUI and UX Agent", "gui_ux"), ("Documentation Agent", "documentation_agent"),
             ("DevOps and Release Agent", "release_manager")]
    output = []
    for role, agent_id in roles:
        recent = query("SELECT * FROM agent_sessions WHERE agent_id=? ORDER BY started_at DESC LIMIT 1", (agent_id,), True)
        output.append({"id": agent_id, "name": role, "role": role, "provider": recent["provider"] if recent else "unconfigured",
                       "state": recent["status"] if recent else "idle", "session_id": recent["thread_id"] if recent else None,
                       "current_task": recent["workflow_id"] if recent and recent["status"] == "running" else None,
                       "implemented": agent_id in {"project_manager", "codex_developer", "independent_code_reviewer", "testing_qa"}})
    return output


@app.post("/api/workflows/{wid}/approve")
def approve(wid: str, background: BackgroundTasks, _: None = Depends(auth)):
    w = require_workflow(wid)
    if w["state"] != "awaiting_approval":
        raise HTTPException(409, "Workflow is not awaiting approval")
    active = query("SELECT COUNT(*) AS n FROM workflows WHERE state IN ('queued','implementing','reviewing','testing','repairing')", one=True)["n"]
    if active >= (1 if w["mode"] == "codex" else MAX_ACTIVE):
        raise HTTPException(429, "Maximum concurrent workflows reached")
    execute("UPDATE approvals SET state='approved',resolved_at=? WHERE workflow_id=? AND state='pending'", (now(), wid))
    transition(wid, "queued")
    message(wid, "project_manager", "codex_developer", "instruction", w["goal"])
    background.add_task(run_workflow, wid)
    return require_workflow(wid)


@app.post("/api/workflows/{wid}/cancel")
def cancel(wid: str, _: None = Depends(auth)):
    w = require_workflow(wid)
    if w["state"] in ("completed", "failed", "cancelled"):
        raise HTTPException(409, "Workflow already ended")
    transition(wid, "cancelled")
    if wid in RUN_CANCEL:
        RUN_CANCEL[wid].set()
    return require_workflow(wid)


@app.post("/api/workflows/{wid}/pause")
def pause(wid: str, _: None = Depends(auth)):
    w = require_workflow(wid)
    if w["state"] not in ("queued", "implementing", "reviewing", "testing", "repairing"):
        raise HTTPException(409, "Workflow cannot be paused")
    transition(wid, "paused", "Will stop at the next safe boundary")
    if wid in RUN_CANCEL:
        RUN_CANCEL[wid].set()
    return require_workflow(wid)


@app.post("/api/workflows/{wid}/instructions")
def instructions(wid: str, item: InstructionInput, _: None = Depends(auth)):
    w = require_workflow(wid)
    if w["state"] in ("completed", "failed", "cancelled"):
        raise HTTPException(409, "Workflow has ended")
    prior = w.get("instructions") or ""
    execute("UPDATE workflows SET instructions=? WHERE id=?", (prior + "\n" + item.text, wid))
    message(wid, "owner", "project_manager", "instruction", item.text)
    return {"accepted": True}


@app.post("/api/workflows/{wid}/feedback")
def feedback(wid: str, item: InstructionInput, _: None = Depends(auth)):
    return instructions(wid, item)


@app.post("/api/workflows/{wid}/retry")
def retry(wid: str, _: None = Depends(auth)):
    w = require_workflow(wid)
    if w["state"] not in ("failed", "blocked", "paused"):
        raise HTTPException(409, "Workflow cannot be retried")
    if w["worktree"] and (w["iteration"] != 0 or query("SELECT 1 FROM agent_sessions WHERE workflow_id=? AND agent_id='codex_developer' LIMIT 1", (wid,), True)):
        raise HTTPException(409, "Existing worktree outcome uncertain; create a new workflow")
    if w["mode"] == "codex" and not w["plan_json"]:
        if query("SELECT * FROM provider_limits WHERE provider='codex'", one=True):
            raise HTTPException(429, "Codex usage limit is active; use manual continuation")
        if recover_plan_from_events(wid):
            return require_workflow(wid)
        transition(wid, "planning", "Retrying read-only plan generation")
        threading.Thread(target=plan_workflow, args=(wid,), daemon=True).start()
        return require_workflow(wid)
    execute("INSERT INTO approvals VALUES(?,?,?,?,?,NULL)", (str(uuid.uuid4()), wid, f"Retry workflow {wid} from base {w['base_commit']}", "pending", now()))
    transition(wid, "awaiting_approval")
    return require_workflow(wid)


@app.post("/api/workflows/{wid}/continue")
def continue_after_usage_limit(wid: str, _: None = Depends(auth)):
    w = require_workflow(wid)
    if w["state"] != "waiting_for_usage_limit":
        raise HTTPException(409, "Workflow is not waiting for a usage limit")
    if w["worktree"] and w["iteration"] >= 2:
        raise HTTPException(409, "Live repair limit reached; inspect the preserved worktree and create a new workflow")
    execute("DELETE FROM provider_limits WHERE provider='codex'")
    if not w["plan_json"]:
        transition(wid, "planning", "Manual continuation requested")
        threading.Thread(target=plan_workflow, args=(wid,), daemon=True).start()
    else:
        scope = f"Continue Codex workflow {wid} after usage limit; existing worktree: {w['worktree'] or 'none'}; current diff must be inspected before approval"
        execute("INSERT INTO approvals VALUES(?,?,?,?,?,NULL)", (str(uuid.uuid4()), wid, scope, "pending", now()))
        transition(wid, "awaiting_approval", "Manual continuation requested")
    return require_workflow(wid)


@app.post("/api/workflows/{wid}/recheck")
def recheck(wid: str, background: BackgroundTasks, _: None = Depends(auth)):
    w = require_workflow(wid)
    if w["state"] not in ("failed", "blocked") or not w["worktree"]:
        raise HTTPException(409, "A preserved failed worktree is required")
    if w["mode"] == "codex" and query("SELECT * FROM provider_limits WHERE provider='codex'", one=True):
        raise HTTPException(429, "Codex usage limit is active")
    transition(wid, "queued", "Manual validation and review recheck; no developer execution")
    background.add_task(recheck_workflow, wid)
    return require_workflow(wid)


def git(path: Path, *args: str):
    return subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True, timeout=30)


def make_worktree(w: dict, p: dict):
    root = DATA / "worktrees"
    root.mkdir(exist_ok=True)
    target = root / w["id"]
    branch = "devorch/" + w["id"]
    result = git(Path(p["path"]), "worktree", "add", "-b", branch, str(target), w["base_commit"])
    if result.returncode:
        raise RuntimeError("Git worktree creation failed: " + result.stderr[-1000:])
    execute("UPDATE workflows SET worktree=? WHERE id=?", (str(target), w["id"]))
    event(w["id"], "git", f"Created isolated worktree at {target}")
    return target


def mock_execute(path: Path, wid: str, step: dict):
    """Apply exactly one deterministic repair in an isolated worktree."""
    relative = Path(step["file"])
    if relative.is_absolute() or ".." in relative.parts:
        raise RuntimeError("Unsafe mock repair path")
    target = (path / relative).resolve()
    if not target.is_relative_to(path.resolve()) or not target.is_file():
        raise RuntimeError("Unsafe mock repair target")
    before = step["from"]
    content = target.read_text()
    if before not in content:
        raise RuntimeError(f"Mock repair source missing in {relative}")
    target.write_text(content.replace(before, step["to"], 1))
    event(wid, "agent", f"Mock developer edited {relative}")


def _codex_agent(wid: str, role: str, path: Path, prompt: str, schema: dict, timeout: int = 300):
    from app.ai_execution import CodexFailure, run_codex
    sid = str(uuid.uuid4())
    execute("INSERT INTO agent_sessions(id,workflow_id,agent_id,provider,thread_id,status,started_at) VALUES(?,?,?,?,?,?,?)",
            (sid, wid, role, "codex", None, "running", now()))
    def emit(kind: str, detail: str, thread_id: str | None):
        if thread_id:
            execute("UPDATE agent_sessions SET thread_id=? WHERE id=?", (thread_id, sid))
        event(wid, kind, detail, role, sid)
    try:
        result, thread_id, process = run_codex(cwd=path, prompt=prompt, role=role, data_dir=DATA / "agent-output",
            emit=emit, cancel_event=RUN_CANCEL.get(wid), schema=schema, timeout=timeout,
            model=os.environ.get("DEVORCH_CODEX_MODEL"))
        execute("UPDATE agent_sessions SET status='completed',thread_id=?,ended_at=? WHERE id=?", (thread_id, now(), sid))
        event(wid, "agent_completed", f"{role}: exit {process.returncode}", role, sid)
        return result, thread_id, sid
    except CodexFailure as exc:
        execute("UPDATE agent_sessions SET status=?,thread_id=?,ended_at=? WHERE id=?", (exc.category, exc.thread_id, now(), sid))
        raise


def plan_workflow(wid: str):
    from app.ai_execution import CodexFailure, PLAN_SCHEMA
    try:
        w = require_workflow(wid)
        p = project(w["project_id"])
        if w["state"] != "planning":
            return
        prompt = ("Act as a software project manager and architect. Inspect this repository read-only. "
                  "Produce a small implementation plan with measurable acceptance criteria and safe validation commands. "
                  "Do not modify files. Return only the requested JSON. Goal: " + w["goal"])
        plan, thread_id, session_id = _codex_agent(wid, "project_manager", Path(p["path"]), prompt, PLAN_SCHEMA)
        store_plan_and_approval(wid, plan, session_id)
    except CodexFailure as exc:
        _provider_failure(wid, exc)
    except Exception as exc:
        event(wid, "error", str(exc), "project_manager")
        transition(wid, "blocked", str(exc)[:300])


def store_plan_and_approval(wid: str, plan: dict, session_id: str | None):
    w = require_workflow(wid)
    p = project(w["project_id"])
    if not isinstance(plan, dict) or not plan.get("acceptance_criteria") or not plan.get("validation_commands"):
        raise RuntimeError("Planner output lacked acceptance criteria or validation commands")
    for command in plan["validation_commands"]:
        validate_command(command)
    execute("UPDATE workflows SET plan_json=?,plan_session_id=? WHERE id=?", (json.dumps(plan), session_id, wid))
    scope = f"Execute real Codex workflow in isolated worktree for {p['path']} at {w['base_commit']}; validation: {json.dumps(plan['validation_commands'])}; criteria: {json.dumps(plan['acceptance_criteria'])}"
    execute("INSERT INTO approvals VALUES(?,?,?,?,?,NULL)", (str(uuid.uuid4()), wid, scope, "pending", now()))
    message(wid, "project_manager", "owner", "plan", json.dumps(plan), session_id)
    transition(wid, "awaiting_approval")


def recover_plan_from_events(wid: str) -> bool:
    rows = query("SELECT detail,execution_id FROM events WHERE workflow_id=? AND kind='item.completed' ORDER BY id DESC", (wid,))
    for row in rows:
        try:
            wrapper = json.loads(row["detail"])
            text = wrapper.get("item", {}).get("text")
            plan = json.loads(text)
            if isinstance(plan, dict) and plan.get("validation_commands") and plan.get("acceptance_criteria"):
                store_plan_and_approval(wid, plan, row["execution_id"])
                return True
        except (TypeError, ValueError, RuntimeError):
            continue
    return False


def _provider_failure(wid: str, exc):
    if exc.category == "usage_limit":
        execute("INSERT INTO provider_limits(provider,blocked_at,reset_hint) VALUES('codex',?,?) ON CONFLICT(provider) DO UPDATE SET blocked_at=excluded.blocked_at,reset_hint=excluded.reset_hint", (now(), exc.reset_hint))
        transition(wid, "waiting_for_usage_limit", exc.reset_hint or "Codex usage limit reached; manual continuation required")
    elif exc.category == "cancelled":
        if require_workflow(wid)["state"] not in ("paused", "cancelled"):
            transition(wid, "cancelled")
    elif exc.category == "authentication_required":
        transition(wid, "blocked", "Codex authentication required")
    elif exc.category == "isolation_unavailable":
        transition(wid, "blocked", str(exc))
    else:
        transition(wid, "failed", str(exc))
    event(wid, "provider_error", f"{exc.category}: {str(exc)}; reset: {exc.reset_hint or 'not supplied'}")


def independent_review(path: Path, wid: str, mode: str, diff: str, candidate_hash: str | None = None):
    if mode == "mock":
        verdict = "changes_present" if diff.strip() else "no_changes"
        event(wid, "review", f"Mock independent review of {len(diff)} diff bytes: {verdict}", "independent_code_reviewer")
        return verdict == "changes_present"
    from app.ai_execution import REVIEW_SCHEMA
    latest_validation = query("SELECT command,exit_code,output,candidate_hash FROM validation WHERE workflow_id=? AND candidate_hash=? ORDER BY id DESC LIMIT 5", (wid, candidate_hash))
    prompt = ("You are an independent reviewer. Inspect the actual files and diff in this worktree. "
              "Do not modify files or execute tests; the orchestrator ran the validation in an isolated sandbox. "
              "Base the test verdict on the recorded exit codes below. Return JSON with verdict and actionable code findings. Goal: "
              + require_workflow(wid)["goal"] + "\nValidation evidence: " + json.dumps(latest_validation)
              + "\nCandidate SHA-256 snapshot: " + str(candidate_hash)
              + "\nGit status:\n" + git(path, "status", "--short").stdout[:5000]
              + "\nDiff:\n" + diff[:30000])
    reviewed, thread_id, sid = _codex_agent(wid, "independent_code_reviewer", path, prompt, REVIEW_SCHEMA)
    if not isinstance(reviewed, dict) or reviewed.get("verdict") not in ("pass", "fail") or not isinstance(reviewed.get("findings"), list):
        raise RuntimeError("Invalid independent review output")
    for finding in reviewed["findings"]:
        execute("INSERT INTO findings(workflow_id,severity,detail,created_at,category,candidate_hash) VALUES(?,?,?,?,?,?)",
                (wid, finding.get("severity", "medium"), str(finding.get("detail", ""))[:2000], now(), finding.get("category", "unverified"), candidate_hash))
    message(wid, "independent_code_reviewer", "project_manager", "review", json.dumps(reviewed), sid)
    return reviewed["verdict"] == "pass" and not any(f.get("severity") in ("high", "critical") for f in reviewed["findings"])


def codex_execute(path: Path, wid: str, goal: str):
    from app.ai_execution import DEVELOPER_SCHEMA
    w = require_workflow(wid)
    prompt = ("You are the Codex developer. Modify only this approved worktree to achieve the goal. "
              "Do not touch other repositories, firmware, hardware, privileged services or credentials. "
              "Return the requested JSON summary. Goal: " + goal + "\nPlan: " + (w.get("plan_json") or "{}")
              + "\nAdditional instructions: " + (w.get("instructions") or ""))
    result, thread_id, sid = _codex_agent(wid, "codex_developer", path, prompt, DEVELOPER_SCHEMA, timeout=600)
    message(wid, "codex_developer", "project_manager", "result", json.dumps(result), sid)
    return result


def validate_command(command: str):
    args = shlex.split(command)
    if not args or args[0] not in {"python", "python3", "pytest", "cargo", "git", "npm", "node"} or any(x in command for x in [";", "|", "&", "`", "$(", ">", "<"]):
        raise RuntimeError("Unsafe validation command")
    if args[0] in {"python", "python3"}:
        if len(args) < 2 or args[1] in {"-c", "-i", "-"}:
            raise RuntimeError("Unsafe Python validation command")
        if args[1] == "-m":
            if len(args) < 3 or args[2] != "pytest" or any((x not in {"-q", "-x", "--disable-warnings"} if x.startswith("-") else ".." in Path(x).parts or Path(x).is_absolute()) for x in args[3:]):
                raise RuntimeError("Unsafe Python validation command")
        elif args[1].startswith("-") or not Path(args[1]).name.startswith("test_") or ".." in Path(args[1]).parts or Path(args[1]).is_absolute():
            raise RuntimeError("Unsafe Python validation command")
    if args[0] == "git" and args != ["git", "diff", "--check"]:
        raise RuntimeError("Unsafe Git validation command")
    return args


def run_validation(path: Path, wid: str, commands: list[str], candidate_hash: str | None = None):
    from app.process_manager import run_process
    all_pass = True
    for command in commands[:20]:
        args = validate_command(command)
        if args[0] == "python":
            args[0] = "python3"
        if args[:2] == ["git", "diff"]:
            args = ["git", "--no-pager", "diff", "--no-ext-diff", *args[2:]]
            isolation = "none"
        else:
            isolation = "required"
        def on_output(stream: str, chunk: str):
            event(wid, f"validation_{stream}", chunk, "testing_qa")
        result = asyncio.run(run_process(args, cwd=path, timeout=120, cancel_event=RUN_CANCEL.get(wid),
            on_output=on_output, secrets=[TOKEN], isolation=isolation, network=False))
        output = (result.stdout + "\n" + result.stderr)[-20000:]
        execute("INSERT INTO validation(workflow_id,command,exit_code,output,created_at,candidate_hash) VALUES(?,?,?,?,?,?)",
                (wid, command, result.returncode, redact(output), now(), candidate_hash))
        execute("INSERT INTO agent_sessions(id,workflow_id,agent_id,provider,thread_id,status,started_at,ended_at) VALUES(?,?,?,?,?,?,?,?)",
                (result.execution_id, wid, "testing_qa", "local_process", None, result.status, now(), now()))
        message(wid, "testing_qa", "project_manager", "validation", f"{command}: exit {result.returncode}; {result.status}", result.execution_id)
        event(wid, "validation", f"{command}: exit {result.returncode}; {result.status}", "testing_qa", result.execution_id)
        all_pass &= result.returncode == 0 and not result.cancelled and not result.timed_out
        if result.cancelled:
            break
    return all_pass


def candidate_snapshot(path: Path) -> str:
    """Hash candidate file names, modes and contents, including untracked files."""
    digest = hashlib.sha256()
    for item in sorted(path.rglob("*")):
        if ".git" in item.relative_to(path).parts:
            continue
        relative = item.relative_to(path).as_posix().encode()
        if item.is_symlink():
            payload = ("link:" + os.readlink(item)).encode()
        elif item.is_file():
            payload = item.read_bytes()
        else:
            continue
        digest.update(len(relative).to_bytes(8, "big") + relative)
        digest.update(len(payload).to_bytes(8, "big") + payload)
    return digest.hexdigest()


def run_workflow(wid: str):
    from app.ai_execution import CodexFailure
    cancel_event = threading.Event()
    RUN_CANCEL[wid] = cancel_event
    try:
        w = require_workflow(wid)
        p = project(w["project_id"])
        if not query("SELECT 1 FROM approvals WHERE workflow_id=? AND state='approved' LIMIT 1", (wid,), True):
            transition(wid, "blocked", "Scoped workflow approval is missing")
            return
        if w["state"] == "cancelled":
            return
        transition(wid, "implementing")
        execute("UPDATE workflows SET started_at=? WHERE id=?", (now(), wid))
        if w["worktree"]:
            path = Path(w["worktree"]).resolve(strict=True)
            if not path.is_relative_to((DATA / "worktrees").resolve()) or not path.is_dir():
                raise RuntimeError("Preserved worktree is unavailable")
            event(wid, "recovery", f"Reusing preserved worktree {path}")
        else:
            path = make_worktree(w, p)
        fixture_path = path / ".devorchestrator-mock.json"
        fixture = json.loads(fixture_path.read_text()) if fixture_path.is_file() else {}
        if w["mode"] == "mock" and not fixture:
            raise RuntimeError("Mock fixture missing: .devorchestrator-mock.json")
        commands = fixture.get("validation", ["git diff --check"]) if w["mode"] == "mock" else json.loads(w["plan_json"])["validation_commands"]
        if not isinstance(commands, list) or not all(isinstance(x, str) for x in commands) or not commands:
            raise RuntimeError("Invalid validation profile")
        if w["iteration"] == 0:
            initial = run_validation(path, wid, commands)
            event(wid, "baseline", "Validation passed" if initial else "Validation failed")
        else:
            prior_baseline = query("SELECT detail FROM events WHERE workflow_id=? AND kind='baseline' ORDER BY id LIMIT 1", (wid,), True)
            initial = bool(prior_baseline and prior_baseline["detail"] == "Validation passed")
        steps = fixture.get("repairs", [])
        if w["mode"] == "mock" and (not isinstance(steps, list) or not steps):
            raise RuntimeError("Mock fixture has no repairs")
        passed = False
        review_passed = False
        diff = None
        max_iterations = 5 if w["mode"] == "mock" else 2
        previous_candidate = None
        previous_findings = None
        for iteration in range(w["iteration"] + 1, max_iterations + 1):
            state = require_workflow(wid)["state"]
            if state in ("cancelled", "paused"):
                return
            execute("UPDATE workflows SET iteration=? WHERE id=?", (iteration, wid))
            transition(wid, "implementing", f"iteration {iteration}")
            if w["mode"] == "mock":
                if iteration > len(steps):
                    break
                mock_execute(path, wid, steps[iteration - 1])
            else:
                goal = w["goal"] if iteration == 1 else ("Repair the failed validation or review findings for goal: " + w["goal"]
                    + "\nActual validation: " + json.dumps(query("SELECT command,exit_code,output FROM validation WHERE workflow_id=? ORDER BY id DESC LIMIT 10", (wid,)))
                    + "\nReview findings: " + json.dumps(query("SELECT severity,detail FROM findings WHERE workflow_id=? ORDER BY id DESC LIMIT 10", (wid,))))
                codex_execute(path, wid, goal)
            if require_workflow(wid)["state"] in ("cancelled", "paused"):
                return
            candidate = candidate_snapshot(path)
            event(wid, "candidate", candidate, "codex_developer")
            if previous_candidate == candidate:
                transition(wid, "failed", "Repair produced no candidate change")
                break
            result = git(path, "diff", "--no-ext-diff", "--")
            diff = result.stdout
            if result.returncode or not diff.strip():
                raise RuntimeError("Developer produced no inspectable diff")
            transition(wid, "testing")
            passed = run_validation(path, wid, commands, candidate)
            validation_candidate = candidate_snapshot(path)
            if require_workflow(wid)["state"] in ("cancelled", "paused"):
                return
            transition(wid, "reviewing")
            prior_finding_id = query("SELECT COALESCE(MAX(id),0) AS id FROM findings WHERE workflow_id=?", (wid,), True)["id"]
            review_passed = independent_review(path, wid, w["mode"], diff, candidate)
            from app.decision import Verdict, decide
            review_candidate = candidate_snapshot(path)
            recent = query("SELECT exit_code FROM validation WHERE workflow_id=? AND candidate_hash=? ORDER BY id DESC LIMIT ?", (wid, candidate, len(commands)))
            finding_rows = query("SELECT severity,detail,category FROM findings WHERE workflow_id=? AND candidate_hash=? AND id>? ORDER BY id DESC", (wid, candidate, prior_finding_id))
            findings_for_decision = [f for f in finding_rows if f["detail"] not in ("Validation failed", "Independent review found issues")]
            decision = decide(candidate=candidate, validation_candidate=validation_candidate,
                review_candidate=review_candidate, exit_codes=[x["exit_code"] for x in recent],
                findings=findings_for_decision, review_verdict="pass" if review_passed else "fail",
                iteration=iteration, max_iterations=max_iterations, previous_candidate=previous_candidate,
                previous_findings=previous_findings)
            event(wid, "decision", f"{decision.verdict}: {decision.reason}; candidate {candidate}", "project_manager")
            if decision.verdict == Verdict.PASS:
                transition(wid, "completed")
                break
            if decision.verdict != Verdict.REPAIR_REQUIRED:
                transition(wid, "failed" if decision.verdict == Verdict.FAILED else "blocked", decision.reason)
                break
            previous_candidate = candidate
            previous_findings = {f["detail"] for f in findings_for_decision}
            message(wid, "project_manager", "codex_developer", "repair", decision.reason)
            transition(wid, "repairing", decision.reason)
        if require_workflow(wid)["state"] not in ("completed", "cancelled", "paused", "waiting_for_usage_limit", "blocked", "failed"):
            transition(wid, "failed", "Repair limit or mock steps exhausted")
        report = {"goal": w["goal"], "mode": w["mode"], "base_commit": w["base_commit"], "worktree": str(path),
            "diff": diff or "", "baseline_passed": initial, "validation_passed": passed, "review_passed": review_passed,
            "iterations": require_workflow(wid)["iteration"], "candidate_hash": candidate_snapshot(path), "completed_at": now()}
        execute("UPDATE workflows SET report=? WHERE id=?", (json.dumps(report), wid))
    except CodexFailure as exc:
        _provider_failure(wid, exc)
    except Exception as exc:
        event(wid, "error", str(exc))
        if require_workflow(wid)["state"] not in ("cancelled", "paused", "waiting_for_usage_limit"):
            transition(wid, "failed", str(exc)[:500])
    finally:
        RUN_CANCEL.pop(wid, None)


def recheck_workflow(wid: str):
    from app.ai_execution import CodexFailure
    RUN_CANCEL[wid] = threading.Event()
    try:
        w = require_workflow(wid)
        path = Path(w["worktree"]).resolve(strict=True)
        if not path.is_relative_to((DATA / "worktrees").resolve()):
            raise RuntimeError("Preserved worktree path is invalid")
        commands = json.loads(w["plan_json"])["validation_commands"] if w["mode"] == "codex" else json.loads((path / ".devorchestrator-mock.json").read_text())["validation"]
        transition(wid, "testing", "Manual recheck")
        passed = run_validation(path, wid, commands)
        if require_workflow(wid)["state"] in ("paused", "cancelled"):
            return
        diff = git(path, "diff", "--no-ext-diff", "--").stdout
        if not diff.strip():
            raise RuntimeError("No worktree diff to review")
        transition(wid, "reviewing", "Manual recheck")
        reviewed = independent_review(path, wid, w["mode"], diff)
        final = "completed" if passed and reviewed else "failed"
        transition(wid, final, "Manual recheck finished")
        report = json.loads(w["report"]) if w["report"] else {}
        report.update({"diff": diff, "validation_passed": passed, "review_passed": reviewed, "rechecked_at": now()})
        execute("UPDATE workflows SET report=? WHERE id=?", (json.dumps(report), wid))
    except CodexFailure as exc:
        _provider_failure(wid, exc)
    except Exception as exc:
        event(wid, "error", str(exc))
        transition(wid, "failed", str(exc)[:500])
    finally:
        RUN_CANCEL.pop(wid, None)


@app.get("/api/workflows/{wid}/report")
def report(wid: str, _: None = Depends(auth)):
    w = require_workflow(wid)
    return json.loads(w["report"]) if w["report"] else {"state": w["state"], "events": events(wid)}


@app.get("/api/workflows/{wid}/diff")
def diff(wid: str, _: None = Depends(auth)):
    w = require_workflow(wid)
    if not w["worktree"]:
        return {"diff": ""}
    try:
        path = Path(w["worktree"]).resolve(strict=True)
    except OSError:
        raise HTTPException(409, "Worktree unavailable")
    if not path.is_dir() or not path.is_relative_to((DATA / "worktrees").resolve()):
        raise HTTPException(409, "Worktree unavailable")
    return {"diff": git(path, "diff", "--no-ext-diff", "--").stdout}


if FRONTEND_DIST and FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="dashboard")
