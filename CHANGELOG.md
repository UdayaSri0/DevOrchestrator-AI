## v0.1.0-preview — 2026-11-26

- FastAPI now serves the compiled dashboard and same-origin API from the installed production launcher; runtime does not require Node.js or Vite.
- Removed the unauthenticated local-token bootstrap route and added a regression test.
- Verified Codex subscription login status without an OpenAI API key; autonomous execution remains blocked and GitHub transport remains disabled by default.
- Rotated the local API token after removing the token bootstrap route.
- Verified installed launch, duplicate-launch handling, shutdown, frontend assets, authenticated API access, and the unavailable bootstrap endpoint.
- Regression suite: 42 Python tests passed; frontend production build passed.

# Changelog

## Personal local plugin setup — 2026-11-26

- Installed DevOrchestrator AI in a personal local plugin marketplace and registered a read-only Codex MCP server.
- Hardened the plugin launcher to use the application's private local token file at runtime and force read-only tools.
- Added launcher permission regression tests and verified 19 read-only MCP tools against the running loopback backend.

## Phase 2E — 2026-11-26

- Added provider capability reporting and a persistent authenticated, idempotent project mailbox with JSON/Markdown exports.
- Added official-format local ChatGPT plugin example, launcher and development skill; extended the MCP bridge with read-only provider/mailbox tools and an opt-in mailbox request tool.
- Verified real local MCP client discovery/authentication and documented the Codex 0.172.0 granular-profile launch incompatibility. Real Codex execution remains blocked.

## Phase 2D — 2026-11-26

- Added a central fail-closed real-agent execution policy, authenticated status API, dashboard indicator, and read-only MCP security-status tool.
- Verified native Codex `/tmp` exclusions block writes but not reads of a synthetic shared-host sentinel; retained the real-agent execution block.
- Added three regression tests; existing mock workflows and MCP read tools remain available.

## Phase 2C — 2026-11-26

- Added deterministic candidate-bound validation and review decisions, finding categories, and regression tests.
- Fixed planner pytest option acceptance, Python executable normalization, and safe pre-development retry using persisted planning evidence.
- Verified one real disposable workflow and local MCP stdio client communication.
- Disabled real Codex development after an effective workspace-write probe found writes outside the approved worktree under `/tmp`.

## 0.1.0 — development

### Phase 2 checkpoint
- Added verified service lifecycle scripts, process identity records, status/restart commands and an API root that points to the dashboard.
- Added isolated asynchronous validation with cancellation, timeout, process-group cleanup and secret redaction.
- Added live Codex planning, development, independent review, bounded repair and manual recheck; persisted agent sessions and communication.
- Added usage-limit waiting state and manual continuation, authenticated SSE event replay, expanded MCP tools and communication dashboard.
- Added additive database migration and pinned Python dependencies.

### Initial prototype
- Local FastAPI/SQLite backend, React dashboard, authenticated project registration, approval-gated mock repair loop and restricted stdio MCP bridge.
