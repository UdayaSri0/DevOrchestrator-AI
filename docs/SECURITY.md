# Security

## Phase 2C effective boundary result

On 2026-11-26, harmless disposable probes showed: Bubblewrap validation could read its workspace but could not write there, read an unrelated repository file, or connect to the network (probe exit 0). Codex `--sandbox read-only` denied writes inside and outside a disposable repository. Codex `--sandbox workspace-write` allowed writes both inside and to `/tmp/devorch-outside-probe.txt` (agent command exit 0). This is a high-severity isolation failure. Real developer execution is disabled in `run_codex` until an additional, effectively tested filesystem boundary is implemented. Do not remove that gate based solely on CLI configuration.

The dashboard and API bind to loopback. The API uses a private bearer token. Keep the application data directory at mode 0700 and its database/token files at mode 0600. Register only repositories you control and inspect exact approval scopes before execution.

Repository-controlled validation runs through Bubblewrap with a read-only worktree, private `/tmp`, minimal environment and no network. If Bubblewrap cannot establish isolation, validation fails closed. `git diff --check` is a narrowly allowed read-only host command. Codex CLI execution uses the installed CLI's `workspace-write` developer and `read-only` reviewer sandbox options with no approval-bypass flag. Codex is not wrapped in the Bubblewrap validation sandbox because it needs supported authentication and model network access; this boundary needs further review.

Worktrees prevent source-tree changes but are not security sandboxes. Agent output, repository files, issue text and command logs remain untrusted. The app does not perform privileged hardware operations, sudo, GitHub publication, push, merge or release. The browser stores the local token in localStorage, so use a trusted local browser profile. Do not expose local ports publicly.
