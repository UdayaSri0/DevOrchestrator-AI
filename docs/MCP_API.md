# MCP bridge

The local MCP server is `bridge/server.py`. It uses the official Python MCP SDK (`MCPServer`, stdio transport), verified with SDK 2.3.0. It forwards narrowly defined requests to the authenticated localhost REST API. It has no shell or arbitrary file tool.

Install the `mcp>=2,<3` package in the project's virtual environment, start the backend, and set `DEVORCH_TOKEN` in the MCP server's environment. `DEVORCH_URL` defaults to `http://127.0.0.1:8000` and accepts only a loopback URL. Start with `python -m bridge.server` from the repository root. Keep stdout reserved for MCP protocol messages.

Default tools include `list_projects`, `get_project_context`, `get_repository_status`, `list_workflows`, `get_workflow_status`, `get_task_result`, `get_development_report`, `get_project_diff`, `get_review_findings`, `get_test_results`, `get_agent_messages`, and legacy aliases. They correspond to authenticated `GET /api/...` routes. UUID project and workflow IDs scope requests.

Set `DEVORCH_MCP_WRITES=true` to additionally register `submit_development_goal`, `submit_review_feedback`, `request_task_retry`, `continue_after_usage_limit`, `request_review_recheck`, and `request_task_cancellation`. These forward to authenticated `POST` routes. The backend still validates the bearer token, project allowlist, state and approval rules. This flag grants no approval; it only makes write tools visible. Do not pass tokens on a command line or commit them to a config file.

Unsupported in this release: arbitrary terminal or file operations, public HTTP MCP hosting, direct ChatGPT conversation history access, write tools for approval decisions, and unimplemented backend capabilities. The REST API remains available for local integrations.

Reference: [official MCP server guide](https://modelcontextprotocol.io/docs/develop/build-server).
