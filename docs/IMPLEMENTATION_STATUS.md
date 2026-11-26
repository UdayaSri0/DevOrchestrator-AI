# Implementation status — 2026-11-26

## Implemented and verified

- Local FastAPI service with bearer authentication and SQLite persistence; project registration requires a Git repository root.
- Approval-gated mock workflow creates an isolated worktree, records a failing baseline, applies deterministic fixture repairs, inspects the actual Git diff, runs validation with recorded exit codes, and persists a final report. The test fixture demonstrates a two-iteration repair ending in success without changing its source repository.
- Recovery marks interrupted active workflows blocked on application startup. No automatic replay occurs.
- React dashboard uses the live backend for projects, workflows, approvals, agent role cards, diffs, events, findings and validation. Desktop and 390px mobile layouts were rendered in a real Chromium browser; authenticated API status was visible.
- MCP bridge has eight read-only tools by default. Write tools require explicit opt-in. Four bridge tests pass.
- Setup and foreground startup scripts work on this host. `scripts/test.sh` produced 8 passing Python tests and a successful frontend build (exit code 0). An unauthenticated API call returned HTTP 401.

## Partially implemented or unverified

- Codex CLI is installed and `codex login status` reports ChatGPT login. The CLI adapter uses supported noninteractive JSONL execution and a separate read-only review invocation. No live Codex workflow was executed, so real integration is unverified.
- Review of mock workflows confirms an actual diff exists; independent AI review is available only in the unverified Codex path. Security review is not a separate automated gate.
- Cancellation is checked between stages but cannot yet terminate a subprocess already running. Validation subprocesses are not isolated from the host beyond a controlled working directory and argument-array invocation. Run only trusted validation profiles in registered repositories.
- SQL schema is created on startup; versioned migrations are absent. A reproducible Python lockfile is absent. Frontend token is stored in browser localStorage.
- GitHub issue, PR and CI integration, optional OpenAI API provider, App Server adapter, workflow templates, SSE, rate limiting, full agent configuration and usage analytics are not implemented. Dashboard agent cards describe roles, not independent running processes. No public remote ChatGPT connection was attempted.

## Evidence

- `scripts/test.sh`: 8 passed; frontend Vite build succeeded; exit code 0.
- `git diff --check`: exit code 0.
- Local authenticated dashboard showed `Local engine ok`; unauthenticated `GET /api/projects`: HTTP 401.
- Browser check used a local Playwright Chromium fallback because the browser access host was unavailable. Desktop viewport 1440×900 and mobile viewport 390×844 rendered. No horizontal overflow was measured.

This is a functional local prototype, not a production release candidate under the master acceptance criteria. The next phase is subprocess isolation, live Codex verification, robust cancellation, versioned migrations, then fuller GitHub and agent integration.
