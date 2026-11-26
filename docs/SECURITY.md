# Security

## Phase 2E security status

A granular per-process Codex profile was attempted without changing global configuration. Codex 0.172.0 started but its agent shell tool failed at the Bubblewrap launch layer (`execvp` could not find the packaged Codex binary; exit 1). This is an execution incompatibility, not evidence of denied filesystem access. The approved file and synthetic host sentinel were unchanged. The production fail-closed gate remains active for planner, developer and reviewer. Mailbox writes require the backend bearer token; MCP write tools are absent by default. Enabling MCP writes only permits scoped requests subject to the existing application approval policy, and mailbox submission never executes a workflow. Mailbox payloads are size-limited and known token patterns are redacted before persistence.

## Phase 2D boundary analysis

Codex's native workspace-write defaults had allowed a write to shared host `/tmp`. CLI overrides `sandbox_workspace_write.exclude_tmpdir_env_var=true`, `exclude_slash_tmp=true`, and `network_access=false` denied the tested `/tmp` write while leaving a read of the same synthetic host sentinel available. This is expected from a write-oriented sandbox but violates DevOrchestrator's policy against unrelated host reads. The existing Bubblewrap validation sandbox has a private `/tmp`, a read-only approved workspace, hidden unrelated files, and no network, but cannot be reused unchanged for an authenticated Codex client: mounting the host's authentication state for the client would make it potentially visible to agent commands. No credentials were read or copied during this investigation. Real Codex execution remains blocked. The security status fingerprint changes with the code policy revision or Codex/Bubblewrap binary identity; it is diagnostic, not proof of verification.

## Phase 2C effective boundary result

On 2026-11-26, harmless disposable probes showed: Bubblewrap validation could read its workspace but could not write there, read an unrelated repository file, or connect to the network (probe exit 0). Codex `--sandbox read-only` denied writes inside and outside a disposable repository. Codex `--sandbox workspace-write` allowed writes both inside and to `/tmp/devorch-outside-probe.txt` (agent command exit 0). This is a high-severity isolation failure. Real developer execution is disabled in `run_codex` until an additional, effectively tested filesystem boundary is implemented. Do not remove that gate based solely on CLI configuration.

The dashboard and API bind to loopback. The API uses a private bearer token. Keep the application data directory at mode 0700 and its database/token files at mode 0600. Register only repositories you control and inspect exact approval scopes before execution.

Repository-controlled validation runs through Bubblewrap with a read-only worktree, private `/tmp`, minimal environment and no network. If Bubblewrap cannot establish isolation, validation fails closed. `git diff --check` is a narrowly allowed read-only host command. Codex CLI execution uses the installed CLI's `workspace-write` developer and `read-only` reviewer sandbox options with no approval-bypass flag. Codex is not wrapped in the Bubblewrap validation sandbox because it needs supported authentication and model network access; this boundary needs further review.

Worktrees prevent source-tree changes but are not security sandboxes. Agent output, repository files, issue text and command logs remain untrusted. The app does not perform privileged hardware operations, sudo, GitHub publication, push, merge or release. The browser stores the local token in localStorage, so use a trusted local browser profile. Do not expose local ports publicly.
