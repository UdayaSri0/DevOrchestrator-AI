import importlib
import json
import uuid
from pathlib import Path

from fastapi.testclient import TestClient


def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVORCH_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DEVORCH_TOKEN", "mailbox-fixture-token")
    import app.main as main
    main = importlib.reload(main)
    project_id = str(uuid.uuid4())
    main.execute("INSERT INTO projects VALUES(?,?,?,?,?)", (project_id, "fixture", str(tmp_path), "main", main.now()))
    return main, TestClient(main.app), project_id, {"Authorization": "Bearer mailbox-fixture-token"}


def example(project_id):
    return {"project_id": project_id, "sender": "external_assistant", "recipient": "project_manager",
            "message_type": "development_request", "payload": {"goal": "small scoped change"},
            "correlation_id": "conversation-1", "idempotency_key": "request-1"}


def test_mailbox_idempotency_and_no_implicit_workflow(tmp_path, monkeypatch):
    main, client, pid, headers = setup(tmp_path, monkeypatch)
    body = example(pid)
    assert client.post("/api/mailbox", json=body).status_code == 401
    first = client.post("/api/mailbox", headers=headers, json=body)
    assert first.status_code == 201
    second = client.post("/api/mailbox", headers=headers, json=body)
    assert second.status_code == 201 and second.json()["id"] == first.json()["id"]
    assert second.json()["status"] == "pending"
    assert main.query("SELECT COUNT(*) AS n FROM mailbox", one=True)["n"] == 1
    assert main.query("SELECT COUNT(*) AS n FROM workflows", one=True)["n"] == 0
    changed = body | {"payload": {"goal": "different"}}
    assert client.post("/api/mailbox", headers=headers, json=changed).status_code == 409


def test_mailbox_reads_exports_and_project_scope(tmp_path, monkeypatch):
    _, client, pid, headers = setup(tmp_path, monkeypatch)
    body = example(pid)
    assert client.post("/api/mailbox", headers=headers, json=body).status_code == 201
    rows = client.get(f"/api/projects/{pid}/mailbox", headers=headers)
    assert rows.status_code == 200 and len(rows.json()) == 1
    assert rows.json()[0]["payload"] == body["payload"]
    exported = client.get(f"/api/projects/{pid}/mailbox/export-json", headers=headers)
    assert exported.json()["messages"][0]["message_type"] == "development_request"
    markdown = client.get(f"/api/projects/{pid}/mailbox/export-markdown", headers=headers).json()["markdown"]
    assert "small scoped change" in markdown
    assert client.get(f"/api/projects/{uuid.uuid4()}/mailbox", headers=headers).status_code == 404
    assert client.get(f"/api/projects/{pid}/mailbox", headers=headers).status_code == 200


def test_mailbox_redacts_token_and_rejects_oversized_payload(tmp_path, monkeypatch):
    _, client, pid, headers = setup(tmp_path, monkeypatch)
    body = example(pid)
    body["payload"] = {"token": "mailbox-fixture-token"}
    result = client.post("/api/mailbox", headers=headers, json=body)
    assert result.status_code == 201
    assert result.json()["payload"]["token"] == "[REDACTED]"
    body["idempotency_key"] = "oversized"
    body["payload"] = {"text": "a" * 21000}
    assert client.post("/api/mailbox", headers=headers, json=body).status_code == 413


def test_mailbox_workflow_must_belong_to_project(tmp_path, monkeypatch):
    main, client, pid, headers = setup(tmp_path, monkeypatch)
    other_project, workflow_id = str(uuid.uuid4()), str(uuid.uuid4())
    main.execute("INSERT INTO projects VALUES(?,?,?,?,?)", (other_project, "other", str(tmp_path / "other"), "main", main.now()))
    main.execute("INSERT INTO workflows(id,project_id,goal,mode,state,base_commit,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                 (workflow_id, other_project, "other goal", "mock", "queued", "a" * 40, main.now(), main.now()))
    body = example(pid) | {"workflow_id": workflow_id}
    assert client.post("/api/mailbox", headers=headers, json=body).status_code == 409


def test_plugin_manifest_and_local_launcher_are_read_only(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[2] / "integrations" / "chatgpt-plugin"
    manifest = json.loads((root / "plugin.json").read_text())
    mcp = json.loads((root / "mcp.json").read_text())
    assert manifest["extensions"]["com.openai"]["requires_local_executor"] is True
    server = mcp["mcpServers"]["devorchestrator-local"]
    assert server["type"] == "stdio"
    assert "DEVORCH_MCP_WRITES" not in json.dumps(mcp)
    assert "DEVORCH_TOKEN" not in json.dumps(mcp)
    assert (root / "skills" / "devorchestrator-development" / "SKILL.md").is_file()
