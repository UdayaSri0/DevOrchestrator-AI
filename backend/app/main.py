"""Local-first DevOrchestrator API. All execution evidence is persisted in SQLite."""
from __future__ import annotations

import hmac
import json
import os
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

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

DATA = Path(os.environ.get("DEVORCH_DATA_DIR", str(Path.home() / ".local/share/devorchestrator-ai"))).expanduser()
DB = DATA / "devorchestrator.sqlite3"
TOKEN_FILE = DATA / "api-token"
DATA.mkdir(parents=True, exist_ok=True)
if not os.environ.get("DEVORCH_TOKEN") and not TOKEN_FILE.exists():
    TOKEN_FILE.write_text(secrets.token_urlsafe(32))
    TOKEN_FILE.chmod(0o600)
TOKEN = os.environ.get("DEVORCH_TOKEN") or TOKEN_FILE.read_text().strip()
DB_LOCK = threading.RLock()
app = FastAPI(title="DevOrchestrator AI", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:7860", "http://localhost:5173", "http://127.0.0.1:5173"], allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])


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
        """)
        c.execute("UPDATE workflows SET state='blocked',updated_at=? WHERE state IN ('implementing','reviewing','testing','repairing')", (now(),))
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


def event(wid: str, kind: str, detail: str):
    execute("INSERT INTO events(workflow_id,kind,detail,created_at) VALUES(?,?,?,?)", (wid, kind, detail[:10000], now()))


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


def require_workflow(wid: str):
    item = query("SELECT * FROM workflows WHERE id=?", (wid,), True)
    if not item:
        raise HTTPException(404, "Workflow not found")
    return item


@app.get("/api/health")
def health(_: None = Depends(auth)):
    return {"status": "ok", "version": "0.1.0", "codex_available": shutil.which("codex") is not None}


@app.get("/api/codex/status")
def codex_status(_: None = Depends(auth)):
    binary = shutil.which("codex")
    if not binary:
        return {"available": False, "authenticated": False, "version": None}
    version = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=10)
    status = subprocess.run([binary, "login", "status"], capture_output=True, text=True, timeout=10)
    return {"available": True, "authenticated": status.returncode == 0, "version": version.stdout.strip(), "status": "authenticated" if status.returncode == 0 else "authentication_required"}


@app.get("/api/projects")
def projects(_: None = Depends(auth)):
    return query("SELECT * FROM projects ORDER BY created_at DESC")


@app.get("/api/projects/{pid}")
def project(pid: str, _: None = Depends(auth)):
    result = query("SELECT * FROM projects WHERE id=?", (pid,), True)
    if not result:
        raise HTTPException(404, "Project not found")
    return result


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
    p = project(item.project_id)
    wid = str(uuid.uuid4())
    base = subprocess.run(["git", "-C", p["path"], "rev-parse", p["branch"]], capture_output=True, text=True, timeout=10)
    if base.returncode:
        raise HTTPException(400, "Configured branch is unavailable")
    ts = now()
    execute("INSERT INTO workflows(id,project_id,goal,mode,state,base_commit,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)", (wid, p["id"], item.goal, item.mode, "awaiting_approval", base.stdout.strip(), ts, ts))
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
    execute("INSERT INTO approvals VALUES(?,?,?,?,?,NULL)", (str(uuid.uuid4()), wid, scope, "pending", ts))
    event(wid, "state", "awaiting_approval")
    return require_workflow(wid)


@app.get("/api/workflows/{wid}")
def workflow(wid: str, _: None = Depends(auth)):
    return require_workflow(wid)


@app.get("/api/workflows/{wid}/events")
def events(wid: str, _: None = Depends(auth)):
    require_workflow(wid)
    return query("SELECT * FROM events WHERE workflow_id=? ORDER BY id", (wid,))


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


@app.get("/api/agents")
def agents(_: None = Depends(auth)):
    return [{"id": role.lower().replace(" ", "_"), "name": role, "role": role, "provider": "codex/mock", "state": "idle"} for role in ["Project Manager", "Software Architect", "Codex Developer", "Independent Code Reviewer", "Security Auditor", "Testing and QA Agent", "GUI and UX Agent", "Documentation Agent", "DevOps and Release Agent"]]


@app.post("/api/workflows/{wid}/approve")
def approve(wid: str, background: BackgroundTasks, _: None = Depends(auth)):
    w = require_workflow(wid)
    if w["state"] != "awaiting_approval":
        raise HTTPException(409, "Workflow is not awaiting approval")
    execute("UPDATE approvals SET state='approved',resolved_at=? WHERE workflow_id=? AND state='pending'", (now(), wid))
    transition(wid, "queued")
    background.add_task(run_workflow, wid)
    return require_workflow(wid)


@app.post("/api/workflows/{wid}/cancel")
def cancel(wid: str, _: None = Depends(auth)):
    w = require_workflow(wid)
    if w["state"] in ("completed", "failed", "cancelled"):
        raise HTTPException(409, "Workflow already ended")
    transition(wid, "cancelled")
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


def independent_review(path: Path, wid: str, mode: str, diff: str):
    if mode == "mock":
        # The mock reviewer inspects actual diff evidence and stays deterministic.
        verdict = "changes_present" if diff.strip() else "no_changes"
        event(wid, "review", f"Mock independent review of {len(diff)} diff bytes: {verdict}")
        return verdict == "changes_present"
    prompt = "Review the actual working tree diff for correctness and security. Do not modify files. Return JSON matching the supplied schema.\n\n" + diff[:30000]
    schema = DATA / "review-schema.json"
    schema.write_text(json.dumps({"type": "object", "properties": {"verdict": {"type": "string", "enum": ["pass", "fail"]}, "findings": {"type": "array", "items": {"type": "string"}}}, "required": ["verdict", "findings"], "additionalProperties": False}))
    output = DATA / f"review-{wid}.json"
    result = subprocess.run(["codex", "exec", "--json", "--sandbox", "read-only", "--output-schema", str(schema), "--output-last-message", str(output), "-C", str(path), prompt], capture_output=True, text=True, timeout=300)
    event(wid, "review", (result.stdout + "\n" + result.stderr)[-20000:])
    if result.returncode:
        raise RuntimeError(f"Independent Codex review exited {result.returncode}")
    try:
        reviewed = json.loads(output.read_text())
    finally:
        output.unlink(missing_ok=True)
    for finding in reviewed.get("findings", []):
        execute("INSERT INTO findings(workflow_id,severity,detail,created_at) VALUES(?,?,?,?)", (wid, "medium", str(finding)[:2000], now()))
    return reviewed.get("verdict") == "pass" and not reviewed.get("findings")


def codex_execute(path: Path, wid: str, goal: str):
    result = subprocess.run(["codex", "exec", "--json", "--sandbox", "workspace-write", "-C", str(path), goal], capture_output=True, text=True, timeout=900)
    output = result.stdout[-30000:] + "\n" + result.stderr[-5000:]
    event(wid, "codex", output)
    if result.returncode:
        raise RuntimeError(f"Codex exited {result.returncode}")


def run_validation(path: Path, wid: str, commands: list[str]):
    all_pass = True
    for command in commands[:20]:
        args = shlex.split(command)
        if not args or args[0] not in {"python", "python3", "pytest", "cargo", "git", "npm", "node"} or any(x in command for x in [";", "|", "&", "`", "$(", ">", "<"]):
            raise RuntimeError("Unsafe validation command")
        if args[0] in {"python", "python3"} and (len(args) < 2 or args[1] in {"-c", "-i", "-", "-m"} and args[1:] != ["-m", "pytest"] or args[1].startswith("-") and args[1:] != ["-m", "pytest"] or args[1].endswith(".py") and not Path(args[1]).name.startswith("test_")):
            raise RuntimeError("Unsafe Python validation command")
        try:
            result = subprocess.run(args, cwd=path, capture_output=True, text=True, timeout=120, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
            code = result.returncode
            output = (result.stdout + "\n" + result.stderr)[-20000:]
        except subprocess.TimeoutExpired:
            code, output = 124, "Validation timed out"
        execute("INSERT INTO validation(workflow_id,command,exit_code,output,created_at) VALUES(?,?,?,?,?)", (wid, command, code, output, now()))
        event(wid, "validation", f"{command}: exit {code}")
        all_pass &= code == 0
    return all_pass


def run_workflow(wid: str):
    try:
        w = require_workflow(wid)
        p = project(w["project_id"])
        if w["state"] == "cancelled":
            return
        transition(wid, "implementing")
        path = make_worktree(w, p)
        fixture_path = path / ".devorchestrator-mock.json"
        fixture = json.loads(fixture_path.read_text()) if fixture_path.is_file() else {}
        if w["mode"] == "mock" and not fixture:
            raise RuntimeError("Mock fixture missing: .devorchestrator-mock.json")
        commands = fixture.get("validation", ["git diff --check"])
        if not isinstance(commands, list) or not all(isinstance(x, str) for x in commands) or not commands:
            raise RuntimeError("Invalid validation profile")
        initial = run_validation(path, wid, commands)
        event(wid, "baseline", "Validation passed" if initial else "Validation failed")
        steps = fixture.get("repairs", [])
        if w["mode"] == "mock" and (not isinstance(steps, list) or not steps):
            raise RuntimeError("Mock fixture has no repairs")
        passed = False
        review_passed = False
        diff = None
        for iteration in range(1, 6):
            if require_workflow(wid)["state"] == "cancelled":
                return
            execute("UPDATE workflows SET iteration=? WHERE id=?", (iteration, wid))
            transition(wid, "implementing", f"iteration {iteration}")
            if w["mode"] == "mock":
                if iteration > len(steps):
                    break
                mock_execute(path, wid, steps[iteration - 1])
            else:
                prompt = w["goal"] if iteration == 1 else f"Repair the previous validation/review failures for this goal: {w['goal']}"
                codex_execute(path, wid, prompt)
            if require_workflow(wid)["state"] == "cancelled":
                return
            transition(wid, "reviewing")
            result = git(path, "diff", "--no-ext-diff", "--")
            diff = result.stdout
            if result.returncode or not diff.strip():
                raise RuntimeError("Developer produced no inspectable diff")
            review_passed = independent_review(path, wid, w["mode"], diff)
            if require_workflow(wid)["state"] == "cancelled":
                return
            transition(wid, "testing")
            passed = run_validation(path, wid, commands)
            if passed and review_passed:
                transition(wid, "completed")
                break
            detail = "Validation failed" if not passed else "Independent review requires human inspection"
            execute("INSERT INTO findings(workflow_id,severity,detail,created_at) VALUES(?,?,?,?)", (wid, "high", detail, now()))
            if iteration < 5:
                transition(wid, "repairing", detail)
        else:
            pass
        if require_workflow(wid)["state"] not in ("completed", "cancelled"):
            transition(wid, "failed", "Repair limit or mock steps exhausted")
        report = {"goal": w["goal"], "mode": w["mode"], "base_commit": w["base_commit"], "worktree": str(path), "diff": diff or "", "baseline_passed": initial, "validation_passed": passed, "review_passed": review_passed, "iterations": require_workflow(wid)["iteration"], "completed_at": now()}
        execute("UPDATE workflows SET report=? WHERE id=?", (json.dumps(report), wid))
    except Exception as exc:
        event(wid, "error", str(exc))
        if require_workflow(wid)["state"] != "cancelled":
            transition(wid, "failed", str(exc)[:500])


@app.get("/api/workflows/{wid}/report")
def report(wid: str, _: None = Depends(auth)):
    w = require_workflow(wid)
    return json.loads(w["report"]) if w["report"] else {"state": w["state"], "events": events(wid)}


@app.get("/api/workflows/{wid}/diff")
def diff(wid: str, _: None = Depends(auth)):
    w = require_workflow(wid)
    if not w["worktree"]:
        return {"diff": ""}
    path = Path(w["worktree"])
    if not path.is_dir() or not path.is_relative_to((DATA / "worktrees").resolve()):
        raise HTTPException(409, "Worktree unavailable")
    return {"diff": git(path, "diff", "--no-ext-diff", "--").stdout}
