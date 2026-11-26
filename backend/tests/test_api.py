import importlib
import json
import os
import subprocess
import time
from pathlib import Path

from fastapi.testclient import TestClient


def repo(tmp_path):
    p = tmp_path / "repo"
    p.mkdir()
    subprocess.run(["git", "init", "-q", str(p)], check=True)
    subprocess.run(["git", "-C", str(p), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(p), "config", "user.email", "test@example.com"], check=True)
    (p / "calc.py").write_text("def add(a, b):\n    return a - b\n")
    (p / "test_calc.py").write_text("from calc import add\nassert add(2, 3) == 5\n")
    (p / ".devorchestrator-mock.json").write_text(json.dumps({"repairs": [{"file": "calc.py", "from": "return a - b", "to": "return a + b"}], "validation": ["python3 test_calc.py"]}))
    subprocess.run(["git", "-C", str(p), "add", "."], check=True)
    subprocess.run(["git", "-C", str(p), "commit", "-qm", "seed"], check=True)
    return p


def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVORCH_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DEVORCH_TOKEN", "test-secret")
    import app.main as main
    main = importlib.reload(main)
    return TestClient(main.app), main


def test_local_token_bootstrap_endpoint_does_not_exist(tmp_path, monkeypatch):
    c, _ = client(tmp_path, monkeypatch)
    response = c.get("/api/local-auth/bootstrap")
    assert response.status_code == 404
    assert "test-secret" not in response.text


def test_auth_and_complete_mock_workflow(tmp_path, monkeypatch):
    c, m = client(tmp_path, monkeypatch)
    assert c.get("/api/projects").status_code == 401
    h = {"Authorization": "Bearer test-secret"}
    p = repo(tmp_path)
    x = c.post("/api/projects", headers=h, json={"name": "Demo", "path": str(p)});
    assert x.status_code == 201, x.text
    project = x.json()
    w = c.post("/api/workflows", headers=h, json={"project_id": project["id"], "goal": "Fix addition", "mode": "mock"})
    assert w.status_code == 201, w.text
    wid = w.json()["id"]
    assert w.json()["state"] == "awaiting_approval"
    assert c.post(f"/api/workflows/{wid}/approve").status_code == 401
    approved = c.post(f"/api/workflows/{wid}/approve", headers=h)
    assert approved.status_code == 200, approved.text
    final = c.get(f"/api/workflows/{wid}", headers=h).json()
    assert final["state"] == "completed"
    report = c.get(f"/api/workflows/{wid}/report", headers=h).json()
    assert report["baseline_passed"] is False
    assert report["validation_passed"] is True
    assert "return a + b" in report["diff"]
    assert (p / "calc.py").read_text().endswith("return a - b\n")
    assert len(c.get(f"/api/workflows/{wid}/validation", headers=h).json()) == 2
    assert c.post(f"/api/workflows/{wid}/approve", headers=h).status_code == 409
    assert c.get(f"/api/workflows/{wid}", headers=h).json()["state"] == "completed"


def test_invalid_repository_and_traversal(tmp_path, monkeypatch):
    c, m = client(tmp_path, monkeypatch)
    h = {"Authorization": "Bearer test-secret"}
    assert c.post("/api/projects", headers=h, json={"name": "bad", "path": str(tmp_path)}).status_code == 400
    p = repo(tmp_path)
    (p / ".devorchestrator-mock.json").write_text(json.dumps({"repairs": [{"file": "../outside", "from": "a", "to": "b"}], "validation": ["git diff --check"]}))
    subprocess.run(["git", "-C", str(p), "add", "."], check=True)
    subprocess.run(["git", "-C", str(p), "commit", "-qm", "unsafe fixture"], check=True)
    pid = c.post("/api/projects", headers=h, json={"name": "Demo", "path": str(p)}).json()["id"]
    wid = c.post("/api/workflows", headers=h, json={"project_id": pid, "goal": "Test unsafe path"}).json()["id"]
    c.post(f"/api/workflows/{wid}/approve", headers=h)
    assert c.get(f"/api/workflows/{wid}", headers=h).json()["state"] == "failed"


def test_two_iteration_repair_and_persistence(tmp_path, monkeypatch):
    c, m = client(tmp_path, monkeypatch)
    h = {"Authorization": "Bearer test-secret"}
    p = repo(tmp_path)
    (p / ".devorchestrator-mock.json").write_text(json.dumps({
        "repairs": [
            {"file": "calc.py", "from": "def add(a, b):", "to": "def add(a, b):  # first attempt"},
            {"file": "calc.py", "from": "return a - b", "to": "return a + b"},
        ],
        "validation": ["python3 test_calc.py"],
    }))
    subprocess.run(["git", "-C", str(p), "add", "."], check=True)
    subprocess.run(["git", "-C", str(p), "commit", "-qm", "two repairs"], check=True)
    pid = c.post("/api/projects", headers=h, json={"name": "Demo", "path": str(p)}).json()["id"]
    wid = c.post("/api/workflows", headers=h, json={"project_id": pid, "goal": "Fix the add function"}).json()["id"]
    c.post(f"/api/workflows/{wid}/approve", headers=h)
    w = c.get(f"/api/workflows/{wid}", headers=h).json()
    assert w["state"] == "completed" and w["iteration"] == 2
    assert len(c.get(f"/api/workflows/{wid}/validation", headers=h).json()) == 3
    assert any("repairing" in e["detail"] for e in c.get(f"/api/workflows/{wid}/events", headers=h).json())
    # Reload app and verify durable records.
    import importlib
    m = importlib.reload(m)
    assert TestClient(m.app).get(f"/api/workflows/{wid}", headers=h).json()["state"] == "completed"


def test_validation_rejects_python_inline_code(tmp_path, monkeypatch):
    _, m = client(tmp_path, monkeypatch)
    import pytest
    with pytest.raises(RuntimeError, match="Unsafe Python"):
        m.run_validation(tmp_path, "not-used", ["python3 -c 'print(1)'"])
