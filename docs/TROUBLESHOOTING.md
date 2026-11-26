# Troubleshooting

- Open the dashboard at `http://127.0.0.1:7860`. Port 8000 is the backend API; its root returns service information, not the dashboard.
- Run `scripts/status.sh` and `scripts/doctor.sh` for port and dependency diagnostics. `scripts/start.sh` refuses occupied ports and does not stop their owners. Set `DEVORCH_PORT` and `DEVORCH_BACKEND_PORT` to distinct free ports if needed.
- If an older `scripts/start.sh` job was suspended with Ctrl+Z, run `jobs -l` in its original terminal, then `fg` and Ctrl+C. The new `scripts/stop.sh` stops only services with verified PID identity records. It will not kill unrelated processes or an unverified legacy job.
- Use `scripts/stop.sh` for idempotent shutdown; `scripts/restart.sh` for a controlled restart. Browser auto-opening is off by default; pass `scripts/start.sh --open-browser` when desired.
- Codex authentication: check `codex --version` and `codex login status`. An authenticated status does not prove a live run succeeded. A provider usage limit places the workflow in `waiting_for_usage_limit`; inspect the preserved worktree and session history before using manual Continue.
- If validation says isolation is unavailable, install or repair rootless Bubblewrap. The application fails closed; it will not run repository tests directly on the host.
- Git worktree failure: inspect repository status and stale worktree registrations. Never delete user worktrees automatically.
- Authentication failure: inspect the private local token file or `DEVORCH_TOKEN` without printing it in shared logs.
- Interrupted workflow: inspect persisted state and evidence. Uncertain external operations are never replayed automatically.
