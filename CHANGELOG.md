# Changelog

## 0.1.0 — development

### Phase 2 checkpoint
- Added verified service lifecycle scripts, process identity records, status/restart commands and an API root that points to the dashboard.
- Added isolated asynchronous validation with cancellation, timeout, process-group cleanup and secret redaction.
- Added live Codex planning, development, independent review, bounded repair and manual recheck; persisted agent sessions and communication.
- Added usage-limit waiting state and manual continuation, authenticated SSE event replay, expanded MCP tools and communication dashboard.
- Added additive database migration and pinned Python dependencies.

### Initial prototype
- Local FastAPI/SQLite backend, React dashboard, authenticated project registration, approval-gated mock repair loop and restricted stdio MCP bridge.
