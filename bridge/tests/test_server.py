import importlib
import os
import unittest
from unittest.mock import patch


class BridgeTests(unittest.TestCase):
    def load(self, writes=False):
        with patch.dict(os.environ, {"DEVORCH_TOKEN": "test-token", "DEVORCH_MCP_WRITES": str(writes).lower()}):
            import bridge.server
            return importlib.reload(bridge.server)

    def test_default_tools_are_read_only(self):
        bridge = self.load()
        names = {tool.name for tool in bridge.mcp._tool_manager.list_tools()}
        self.assertIn("list_projects", names)
        self.assertNotIn("submit_development_goal", names)
        self.assertNotIn("request_task_cancellation", names)

    def test_write_tools_require_explicit_flag(self):
        bridge = self.load(True)
        names = {tool.name for tool in bridge.mcp._tool_manager.list_tools()}
        self.assertIn("submit_development_goal", names)
        self.assertIn("request_task_cancellation", names)

    def test_backend_request_uses_bearer_and_fixed_path(self):
        bridge = self.load()
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
        with patch.object(bridge, "urlopen", return_value=Response()) as open_, patch.object(bridge.json, "load", return_value={"ok": True}):
            self.assertEqual(bridge.api("GET", "/api/projects"), {"ok": True})
            req = open_.call_args.args[0]
            self.assertEqual(req.get_header("Authorization"), "Bearer test-token")
            self.assertEqual(req.full_url, "http://127.0.0.1:8000/api/projects")
        with self.assertRaises(Exception):
            bridge.api("GET", "/api/../secrets")

    def test_goal_validation(self):
        bridge = self.load(True)
        with self.assertRaises(Exception):
            bridge.submit_development_goal("d5591c7a-28b7-49fd-9e07-ef14f5c43082", "", "mock")
        with self.assertRaises(Exception):
            bridge.submit_development_goal("d5591c7a-28b7-49fd-9e07-ef14f5c43082", "safe", "shell")


if __name__ == "__main__":
    unittest.main()
