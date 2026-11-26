import importlib
from pathlib import Path

from fastapi.testclient import TestClient


def test_real_workflow_fails_closed_and_security_status_is_authenticated(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVORCH_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DEVORCH_TOKEN", "fixture-token")
    import app.main as main
    main = importlib.reload(main)
    client = TestClient(main.app)
    url = "/api/execution-security/status"
    assert client.get(url).status_code == 401
    headers = {"Authorization": "Bearer fixture-token"}
    status = client.get(url, headers=headers)
    assert status.status_code == 200
    assert status.json()["enabled"] is False
    assert status.json()["unverified_boundaries"]
    denied = client.post("/api/workflows", headers=headers,
        json={"project_id": "unused", "goal": "Make a real change", "mode": "codex"})
    assert denied.status_code == 503
    assert "authentication" in denied.json()["detail"]


def test_policy_fingerprint_changes_with_binary_identity(tmp_path, monkeypatch):
    from app import execution_security
    codex = tmp_path / "codex"
    codex.write_text("version one")
    monkeypatch.setattr(execution_security.shutil, "which", lambda name: str(codex) if name == "codex" else None)
    first = execution_security.security_status()["fingerprint"]
    codex.write_text("version two is different")
    assert execution_security.security_status()["fingerprint"] != first


def test_unapproved_or_invalid_workspace_cannot_run(tmp_path):
    from app.execution_security import require_secure_agent
    import pytest
    with pytest.raises(ValueError, match="workspace"):
        require_secure_agent("codex_developer", tmp_path / "missing")
    with pytest.raises(RuntimeError, match="blocked"):
        require_secure_agent("codex_developer", Path(tmp_path))


def test_workflow_runner_requires_scoped_approval(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVORCH_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DEVORCH_TOKEN", "fixture-token")
    import app.main as main
    main = importlib.reload(main)
    import uuid
    project_id, workflow_id = str(uuid.uuid4()), str(uuid.uuid4())
    main.execute("INSERT INTO projects VALUES(?,?,?,?,?)", (project_id, "fixture", str(tmp_path), "main", main.now()))
    main.execute("INSERT INTO workflows(id,project_id,goal,mode,state,base_commit,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                 (workflow_id, project_id, "fixture goal", "mock", "queued", "a" * 40, main.now(), main.now()))
    main.run_workflow(workflow_id)
    assert main.require_workflow(workflow_id)["state"] == "blocked"
    assert main.require_workflow(workflow_id)["worktree"] is None


def test_provider_capabilities_do_not_claim_unverified_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVORCH_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DEVORCH_TOKEN", "fixture-token")
    import app.main as main
    main = importlib.reload(main)
    monkeypatch.setattr(main, "codex_status", lambda: {"available": True, "authenticated": True})
    response = TestClient(main.app).get("/api/providers/capabilities", headers={"Authorization": "Bearer fixture-token"})
    assert response.status_code == 200
    codex = response.json()[0]
    assert codex["authenticated"] is True and codex["execution_enabled"] is False
    assert codex["workspace_read_isolation"] is False
    assert codex["credential_isolation"] is False
    assert codex["verification_timestamp"] is None
    assert len(codex["configuration_fingerprint"]) == 64
