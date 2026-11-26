# Codex integration

## Phase 2E granular profile probe

[OpenAI's permissions guide](https://learn.chatgpt.com/docs/permissions) documents named filesystem profiles; [agent approval guidance](https://learn.chatgpt.com/docs/agent-approvals-security) and [App Server documentation](https://learn.chatgpt.com/docs/app-server) describe supported client/approval surfaces. The installed `codex-cli 0.172.0` accepted per-process `default_permissions` and the requested profile, but agent shell commands failed before running: the profile's Bubblewrap mount could not resolve the standalone packaged Codex binary under the user's home directory. Actual read/write/network restrictions therefore remain unverified. No global Codex config, auth store or host security setting was changed. The existing ChatGPT login remains available to the CLI, but cannot justify enabling this application’s real execution mode.

## Phase 2D real execution policy

Codex CLI 0.172.0 and existing ChatGPT authentication were available during probes. Native CLI overrides outrank trusted project config, per [OpenAI configuration precedence](https://learn.chatgpt.com/docs/config-file/config-basic). [OpenAI advanced configuration](https://learn.chatgpt.com/docs/config-file/config-advanced) documents workspace-write `/tmp` exclusions and shell environment controls. An effective probe showed write exclusion but not host-read exclusion. [OpenAI permissions profiles](https://learn.chatgpt.com/docs/permissions) describe narrower filesystem grants, but the installed `codex sandbox -P` helper failed before its test command started. No unverified profile is enabled. The application returns HTTP 503 for new real workflows and exposes `/api/execution-security/status`; existing ChatGPT login does not imply execution authorization. The next implementation must verify both client authentication and agent command isolation before removing the gate.

The installed Codex CLI was 0.172.0 during development. Its help confirms `codex exec` for noninteractive execution, `codex exec resume` for continuation, `codex exec review`, `codex mcp add`, and `codex login status`. `codex login status` reported “Logged in using ChatGPT”; this does not by itself verify a live orchestrated execution.

To connect Codex to a running local DevOrchestrator backend, install project dependencies and export `DEVORCH_TOKEN` in the shell. Run the following command, replacing the absolute path with your checkout path:

```bash
codex mcp add devorchestrator -- /ABSOLUTE/PATH/TO/DevOrchestrator-AI/backend/.venv/bin/python /ABSOLUTE/PATH/TO/DevOrchestrator-AI/bridge/server.py
codex mcp list
```

Codex launches the bridge as a stdio MCP server. The bridge inherits `DEVORCH_TOKEN` from its process environment. Keep `DEVORCH_MCP_WRITES` unset for read-only tools. To expose goal submission and cancellation, deliberately set `DEVORCH_MCP_WRITES=true` before starting Codex; backend authorization and approval gates remain in force. Avoid `codex mcp add --env DEVORCH_TOKEN=...` because that may persist a secret in configuration.

The backend's local execution adapter should run Codex in an isolated worktree with explicit arguments, a sandbox policy and a timeout. Never use approval-bypass flags as a default. See [Codex repository](https://github.com/openai/codex) and [Codex documentation](https://developers.openai.com/learn/codex).

## Live verification

On 2026-11-26 the installed CLI completed real planning, development, and separate read-only review sessions against a disposable Python repository. Session IDs, JSONL events and actual validation exit codes are persisted. The developer run uses `workspace-write`; planning and review use `read-only`. A usage limit is recorded as `waiting_for_usage_limit` and requires manual continuation. No separate OpenAI API key was used.
