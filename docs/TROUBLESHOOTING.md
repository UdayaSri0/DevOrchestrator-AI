# Troubleshooting

- Port 7860 busy: configure `DEVORCH_PORT` to a free local port.
- Codex unavailable: check `codex --version` and `codex login status`; use mock mode while diagnosing.
- Git worktree failure: inspect the repository status and stale worktree registrations; never delete user worktrees automatically.
- Authentication failure: check the private local token file or `DEVORCH_API_TOKEN` without printing it.
- Workflow interrupted: inspect persisted state and evidence. Do not replay uncertain external operations automatically.
