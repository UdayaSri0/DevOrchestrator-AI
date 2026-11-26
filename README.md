# DevOrchestrator AI

A local-first, approval-gated software development orchestrator. Version 0.1.0 is under active implementation.

## Quick start

```bash
scripts/setup.sh
scripts/start.sh
```

Open <http://127.0.0.1:7860>. The dashboard asks for the API token generated at `~/.local/share/devorchestrator-ai/api-token`; keep this file private. The API binds to `127.0.0.1:8000` and the dashboard to `127.0.0.1:7860`. Set `DEVORCH_PORT` and `DEVORCH_BACKEND_PORT` if necessary.

Run `scripts/test.sh` for checks, `scripts/status.sh` for service state, and `scripts/doctor.sh` for diagnostics. Press Ctrl+C or run `scripts/stop.sh` to stop verified script-managed services. `scripts/restart.sh` performs a controlled restart. Browser opening is optional with `scripts/start.sh --open-browser`. Port 8000 serves the API; its root explains the dashboard URL.

See [implementation status](docs/IMPLEMENTATION_STATUS.md), [architecture](docs/ARCHITECTURE.md), [installation](docs/INSTALLATION.md), and [security](docs/SECURITY.md).
