# Phase 2 development checkpoint — 2026-11-26

## Phase 2E checkpoint — 2026-11-26

- Granular profile candidate tested per process with `default_permissions=devorchestrator-workspace`, `:workspace`, `:root=deny`, `:minimal=read`, `/tmp` denial and network disabled. The model started, but both shell commands exited 1 before execution: `bwrap: execvp .../codex: No such file or directory`. Approved file and synthetic host sentinel stayed unchanged. No profile boundary was verified; real execution remains blocked.
- Added provider capability API and dashboard/MCP reporting, mailbox API and JSON/Markdown exports, and official-format local plugin example with a development skill. Mailbox messages are requests only; they never start workflows. Duplicate idempotency keys return the existing message or 409 on conflict.
- Real stdio MCP client through the packaged launcher: 19 read-only tools; 26 with explicit write enable. Provider/security/mailbox reads succeeded; default write was unregistered; enabled mailbox submission and exact duplicate succeeded with the same result; a wrong token produced HTTP 401.
- Next: resolve the installed Codex profile helper's packaged-binary mount incompatibility or install a supported stable release after review, then run effective role-specific isolation probes before any live workflow.

## Phase 2D checkpoint — 2026-11-26

- Codex CLI: 0.172.0. Native `exclude_slash_tmp` denied writing `/tmp/devorch-phase2d-host-sentinel` (exit 1) but permitted reading it (exit 0); approved workspace write exited 0. The sentinel remained unchanged. This confirms the prior `/tmp` target was shared host storage, not private temporary storage.
- `codex sandbox -P` with a restricted named permission profile failed before executing its probe: the packaged Codex binary was unavailable inside its Bubblewrap mount. This is not permission evidence.
- Central execution policy blocks planner, developer, and reviewer launches and new real workflows with an actionable diagnostic. It uses a code-owned revision and executable identity fingerprint; no database flag can enable it. Authenticated status is available through API, dashboard, and a new read-only MCP tool.
- Actual MCP stdio client discovered 16 read-only tools, retrieved security status and prior evidence, and rejected an unregistered write tool.
- No fresh secure live workflow was run because host-read and authentication separation remain unverified. Next: implement a broker or verified agent command profile that hides host files and credentials while preserving client authentication, then perform effective probes and one fresh workflow.

## Phase 2C checkpoint — 2026-11-26

- Candidate-bound decision engine and regression tests implemented. Fresh disposable workflow `4ff9eee8-dfae-4900-aeec-e8d1c5bce590` completed automatically with one implementation iteration and no repair; candidate validation exit 0, independent reviewer completed, source clean.
- Initial planner command needed safe `python` to `python3` normalization; an earlier isolated validation exit 2 occurred before the candidate. The workflow recovered the persisted plan without another AI planning call.
- Bubblewrap fixture exited 0 and denied unrelated file reads, workspace writes, and network. Codex read-only fixture denied both tested writes. Codex developer workspace-write fixture allowed an outside `/tmp` write: high-severity boundary failure. Real development is now fail-closed.
- Actual MCP stdio client discovered 15 read-only tools, retrieved projects, workflow, report, findings, and validation; an unregistered write tool was rejected.
- Next task: add and verify an outer Codex developer sandbox that limits writes to the approved worktree and required session storage, then remove the fail-closed gate and repeat the live workflow.

## Recovered work

The interrupted agents left a service lifecycle manager, subprocess manager, MCP extensions, SSE hook and communication UI. Their turns ended at a usage limit; their files were inspected and tested before integration. No agent completion was inferred from its interrupted status.

## Live demonstration

- Disposable source: `/tmp/devorch-phase2-demo`, initial and final source commit `cd116b40f51bde864134756e1738a4875eab32da`; source working tree clean.
- Isolated execution data: `/tmp/devorch-phase2-data`; workflow `588e7a54-5dcd-45ce-ba18-6fc9fa5a7ab2`.
- Real planner, developer, independent reviewer and recheck reviewer sessions persisted. The developer worktree diff changes `return a - b` to `return a + b` in `calc.py`.
- Validation exit sequence: 1 → 0 → 0. Review environment finding triggered a second developer attempt. That attempt made no additional diff, and the bounded loop stopped. Manual recheck completed using the preserved worktree.
- Result: workflow `completed`, two developer iterations, final validation and review true, source unchanged. Five Codex sessions, 112 events and seven messages were recorded before the final code changes to the event schema.

## Current Git state

Phase 2 implementation was created in this repository on `main`. No remote push, merge or release occurred. Three local commits record the work: `914f82f` (lifecycle and process isolation), `61e8436` (Codex workflows, bridge and UI), and a third local documentation commit. The working tree is clean as of the checkpoint. Disposable demo and application data remain outside the repository.

## Next actionable task

Run one fresh live workflow with the corrected validation-before-review order and deliberate two-step acceptance criteria. Then perform a security review of Codex process isolation, provider-output redaction and token storage before calling this a release candidate.
