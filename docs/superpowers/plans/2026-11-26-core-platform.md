# DevOrchestrator AI Core Platform Implementation Plan

> **For agentic workers:** Use a verified, testable vertical slice and review actual evidence before marking tasks done.

**Goal:** Build a local-first orchestration application that registers a repository and runs an approval-gated implementation, review, test and repair workflow.

**Architecture:** FastAPI and SQLite own authenticated state and process orchestration. React consumes the API. A restricted MCP bridge exposes project and workflow context. Automated edits occur only in disposable worktrees.

**Tech Stack:** Python 3.14, FastAPI, SQLite, React, TypeScript, Vite, Codex CLI, Git.

**Spec:** User supplied master development instructions, attached to this task.

## Global constraints

- Version 0.1.0.
- Localhost binding and authenticated writes.
- Maximum five repair iterations; two concurrent development tasks; 120 minute workflow runtime.
- No writes to G-Helper Linux during initial development or tests.
- No GitHub publication, push, merge or release without explicit approval.

## Tasks

- [x] Audit environment and document verified tools, authentication status, resource and repository state.
- [ ] Implement backend persistence, authenticated API, project registration and state transition validation; test with disposable data.
- [ ] Implement mock and Codex CLI providers, worktree execution, diff review, validation and bounded repair; test with a disposable Git repository.
- [ ] Implement dashboard using actual API data; verify build and browser behavior.
- [ ] Implement restricted MCP bridge and document client configuration; test read and denied write behavior.
- [ ] Add setup, start, stop, doctor and test scripts; verify clean setup.
- [ ] Run complete automated test suite and live local service smoke test.
- [ ] Update implementation status, limitations and release checklist from actual evidence.

## Review focus

- Untrusted project paths must not escape allowed roots.
- Failed or timed-out process results must not be reported as passed.
- Interrupted execution must not be replayed automatically.
- Approval must match exact operation and workflow.
- Mock evidence must never be presented as a live Codex execution.
