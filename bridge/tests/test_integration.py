"""Bridge-to-backend authentication checks without a live external service."""
import importlib
import json
from io import BytesIO
from urllib.error import HTTPError
from urllib.parse import urlsplit
from unittest.mock import patch

from fastapi.testclient import TestClient


def test_bridge_reads_real_backend_and_rejects_bad_token(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVORCH_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DEVORCH_TOKEN", "bridge-integration-secret")
    import app.main as main
    main = importlib.reload(main)
    import bridge.server as bridge
    bridge = importlib.reload(bridge)
    client = TestClient(main.app)

    class Response:
        def __init__(self, value): self.value = value
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, *args): return self.value

    def transport(request, timeout):
        path = urlsplit(request.full_url).path
        response = client.request(request.get_method(), path, headers={"Authorization": request.get_header("Authorization")})
        if response.status_code >= 400:
            raise HTTPError(request.full_url, response.status_code, response.text, {}, None)
        return Response(response.content)

    with patch.object(bridge, "urlopen", side_effect=transport):
        assert bridge.list_projects() == []
        monkeypatch.setattr(bridge, "TOKEN", "wrong")
        try:
            bridge.list_projects()
        except bridge.ToolError as exc:
            assert "401" in str(exc)
        else:
            raise AssertionError("Backend accepted an invalid bridge token")
