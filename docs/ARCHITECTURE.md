# Architecture

DevOrchestrator is a local-first application with a FastAPI backend, SQLite state store, React dashboard, and optional MCP bridge. A project allowlist controls which existing repositories can be registered. Each workflow keeps durable states and evidence. Implementation occurs in a separate Git worktree; review reads the actual diff, and validation records command output and exit codes. Plans and sensitive actions pass scoped approval gates. Mock execution is labeled and used for offline verification. Codex CLI execution uses the installed noninteractive JSONL interface with workspace-write sandbox. The bridge delegates to authenticated backend endpoints; it does not expose a shell.

## Decision records

### ADR-001: local CLI first
Codex CLI is present and authenticated. Use `codex exec` as the first real provider. App Server and SDK support remain adapters until their behavior is verified.

### ADR-002: SQLite durability
SQLite stores workflows, transitions, approvals, execution evidence and projects on the local machine. In-flight work on restart must be marked uncertain rather than replayed automatically.

### ADR-003: isolated repository work
Only disposable worktrees may be modified by automated development. The source repository and unrelated worktrees remain untouched.
