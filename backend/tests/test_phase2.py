import importlib
import json
import uuid
from pathlib import Path

from fastapi.testclient import TestClient


def isolated_app(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVORCH_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DEVORCH_TOKEN", "phase2-test-token")
    import app.main as main
    return importlib.reload(main)


def seeded_workflow(main, tmp_path, *, mode="codex", state="planning"):
    root = tmp_path / "source"
    root.mkdir()
    pid, wid = str(uuid.uuid4()), str(uuid.uuid4())
    main.execute("INSERT INTO projects VALUES(?,?,?,?,?)", (pid, "Demo", str(root), "main", main.now()))
    main.execute("INSERT INTO workflows(id,project_id,goal,mode,state,base_commit,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                 (wid, pid, "Fix addition", mode, state, "a" * 40, main.now(), main.now()))
    return pid, wid


def test_usage_limit_persists_and_blocks_new_codex_work(tmp_path, monkeypatch):
    from app.ai_execution import CodexFailure
    main = isolated_app(tmp_path, monkeypatch)
    pid, wid = seeded_workflow(main, tmp_path)
    main._provider_failure(wid, CodexFailure("usage_limit", "usage limit", "thread-1", "try again at 18:46"))
    client = TestClient(main.app)
    headers = {"Authorization": "Bearer phase2-test-token"}
    assert main.require_workflow(wid)["state"] == "waiting_for_usage_limit"
    assert client.get("/api/codex/status", headers=headers).json()["status"] == "rate_limited"
    denied = client.post("/api/workflows", headers=headers, json={"project_id": pid, "goal": "Fix a small bug", "mode": "codex"})
    assert denied.status_code == 429
    monkeypatch.setattr(main, "plan_workflow", lambda _wid: None)
    resumed = client.post(f"/api/workflows/{wid}/continue", headers=headers)
    assert resumed.status_code == 200 and resumed.json()["state"] == "planning"
    assert main.query("SELECT * FROM provider_limits WHERE provider='codex'", one=True) is None


def test_recover_plan_uses_persisted_ai_output_without_new_execution(tmp_path, monkeypatch):
    main = isolated_app(tmp_path, monkeypatch)
    _, wid = seeded_workflow(main, tmp_path, state="blocked")
    plan = {"summary": "Small fix", "tasks": ["Fix calc.py"],
            "acceptance_criteria": ["Addition passes"],
            "validation_commands": ["python3 -m pytest test_calc.py"]}
    wrapper = {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(plan)}}
    main.event(wid, "item.completed", json.dumps(wrapper), "project_manager", "session-1")
    client = TestClient(main.app)
    result = client.post(f"/api/workflows/{wid}/retry", headers={"Authorization": "Bearer phase2-test-token"})
    assert result.status_code == 200 and result.json()["state"] == "awaiting_approval"
    assert json.loads(result.json()["plan_json"]) == plan
    assert len(main.query("SELECT * FROM approvals WHERE workflow_id=?", (wid,))) == 1


def test_event_replay_and_api_root(tmp_path, monkeypatch):
    main = isolated_app(tmp_path, monkeypatch)
    _, wid = seeded_workflow(main, tmp_path)
    main.event(wid, "first", "one")
    main.event(wid, "second", "two")
    client = TestClient(main.app)
    headers = {"Authorization": "Bearer phase2-test-token"}
    rows = client.get(f"/api/workflows/{wid}/events", headers=headers).json()
    replay = client.get(f"/api/workflows/{wid}/events?after={rows[0]['id']}", headers=headers).json()
    assert [x["detail"] for x in replay] == ["two"]
    assert client.get("/").json()["dashboard"].startswith("http://127.0.0.1:")
    assert client.get("/api/health/public").json()["status"] == "ok"


def test_codex_failure_categories():
    from app.ai_execution import classify_failure
    limit = classify_failure("You've hit your usage limit. Try again at 6:46 PM.", "thread-2")
    assert limit.category == "usage_limit" and limit.thread_id == "thread-2"
    assert limit.reset_hint == "Try again at 6:46 PM"
    assert classify_failure("Authentication required: please login").category == "authentication_required"
    assert classify_failure("unexpected crash").category == "execution_failed"
