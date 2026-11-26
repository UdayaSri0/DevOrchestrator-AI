# Implementation status — Phase 2 checkpoint, 2026-11-26

## Personal plugin connection update

A personal local marketplace and Codex MCP entry are configured without a token in either manifest. The packaged launcher now reads the application's own user-owned mode-600 token file and forces read-only MCP mode. The DevOrchestrator repository is registered in the local backend; a compatible MCP client discovered 19 read-only tools and retrieved that project and security status. Actual ChatGPT Chat loading awaits desktop restart and in-app verification. Real Codex development execution remains blocked by the independent security policy.

## Phase 2E communication and provider checkpoint

A local official-format plugin example now lives in `integrations/chatgpt-plugin/` and launches the existing authenticated stdio MCP bridge. The read-only bridge has 19 tools; the optional write switch has 26 total. A persistent project-scoped mailbox stores typed messages with correlation and idempotency keys, authenticates every API request, and exports JSON or Markdown. Provider capabilities report availability, authentication, isolation, cancellation, roles, fingerprint and blocking reason. Real Codex execution remains blocked: the installed 0.172.0 granular profile probe failed before any agent command ran because its packaged Codex binary was unavailable inside the profile's Bubblewrap mount. No secure live workflow was attempted.

## Phase 2D execution boundary

Real Codex execution remains disabled. Installed Codex CLI 0.172.0 accepts `sandbox_workspace_write.exclude_tmpdir_env_var=true` and `exclude_slash_tmp=true`; an effective probe then denied writing a shared `/tmp` sentinel but still allowed reading it. That native behavior does not meet DevOrchestrator's stricter host-read policy. A Bubblewrap validation process meets the tested file and network restrictions, but wrapping the authenticated Codex client would expose its authentication store to agent-controlled commands unless a separate broker or verified permission boundary is added. A central fail-closed policy now blocks all real Codex roles, rejects new real workflows, and reports status via API, dashboard, and MCP.

## Phase 2C update

The deterministic decision engine binds validation and review to a SHA-256 candidate snapshot, classifies actionable and environmental findings, and enforces repair and stale-evidence limits. A fresh disposable workflow completed automatically in one iteration with real Codex planning, development, validation (exit 0), and read-only review. The original source remained clean. A later effective permission probe found that Codex `workspace-write` could write under `/tmp` outside the approved worktree. Real developer execution is now blocked pending a verified outer filesystem boundary. The live workflow predates this gate and does not prove secure isolation.

## Verified

- Lifecycle scripts now track backend and frontend process identities separately, use process groups, detect stale records and occupied ports, and stop only verified script-managed processes. Ctrl+C shutdown and repeated stop both completed safely. The API root at `127.0.0.1:8000/` now identifies the backend and points to the dashboard at port 7860.
- The process manager runs argument arrays asynchronously, captures actual exit codes, streams capped/redacted output, enforces timeouts, and terminates child process groups. Linux Bubblewrap validation hides unrelated files, mounts the worktree read-only, and disables network. Tests proved blocked file access, blocked writes, blocked network, cancellation, child cleanup, timeout and fail-closed behavior.
- Live Codex used existing ChatGPT CLI login in a disposable repository. A real read-only planner produced JSON; a real developer edited only `calc.py` in an isolated worktree; a separate real read-only reviewer inspected the diff. Validation had exit codes 1 (baseline), 0 (after edit), and 0 (manual recheck). The completed workflow has five persisted Codex sessions, 112 events, seven messages and a final report. The original source repository remained clean at commit `cd116b40f51bde864134756e1738a4875eab32da`.
- A reviewer environment finding caused a second bounded developer attempt, which made no diff change. The workflow stopped instead of looping. A manual recheck used the preserved worktree, recorded validation evidence, and a fresh independent review, then completed. This demonstrates repair dispatch and safe recovery; it does not prove a successful second code correction.
- Agent communication is persisted and streamed by authenticated SSE with event IDs and replay. The dashboard displayed 112 real events with a live stream connection. No simulated messages were used.
- The stdio MCP bridge exposes scoped read tools by default; writes are opt-in and still require backend bearer authentication. A bridge-to-backend integration test verifies accepted and rejected tokens.
- Version 2 additive schema migration preserves existing tables and adds agent sessions, messages, provider limits and workflow plan fields. Python dependencies are pinned in `backend/requirements.lock`; the frontend uses `package-lock.json`.

## Usage-limit recovery

Provider-reported usage limits are distinguished from authentication and generic failures, stored as `waiting_for_usage_limit`, and exposed through provider status. Automatic new Codex work is blocked while that state is active. The worktree, session IDs and events remain intact. Manual continuation requires an explicit API action; workflows at the two-iteration live limit cannot be repeated automatically. The reset hint is shown only when supplied by the provider. This path is covered by deterministic tests; no real usage-limit response was encountered in the live demo.

## Remaining limitations

- The live run required manual recheck after the reviewer treated its inability to run pytest in a read-only context as a finding. The reviewer prompt now uses the orchestrator's isolated validation results; that changed ordering was not re-demonstrated in a fresh full run.
- Codex itself uses its documented `workspace-write` and `read-only` sandbox policies. Bubblewrap is enforced for repository-controlled validation, but not as an outer sandbox for Codex because the CLI needs network and login state. Host isolation of the Codex process should receive a dedicated security audit.
- Planning, development and review are real execution contexts; the other named dashboard roles are not all independent AI agents yet. Security audit and GUI/documentation/release roles remain planned. GitHub, remote ChatGPT, and paid OpenAI API orchestration remain unavailable.
- No actual provider usage-limit event or mid-command cancellation of a live Codex session was observed. Those paths have deterministic coverage only. Terminal logs and repository content should still be treated as untrusted.
- The local UI stores its bearer token in browser localStorage. Do not expose the dashboard to an untrusted browser profile or public network.

## Checks

At checkpoint: `scripts/test.sh` — 21 Python tests passed and frontend build succeeded, exit 0. `npm audit --omit=dev --audit-level=high` — 0 vulnerabilities, exit 0. `pip check` — no broken requirements, exit 0. `git diff --check` — exit 0. Browser check used local Playwright Chromium because the computer browser host was unavailable. Backend and dashboard were stopped after verification.
