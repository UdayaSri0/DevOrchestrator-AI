# DevOrchestrator AI — v0.1.0-preview

A local-first development dashboard with a FastAPI backend, React frontend, authenticated local API, persistent project data, workflow history, and read-only MCP tools.

## Installed Linux preview

The installed launcher serves the compiled React app and API from FastAPI on loopback. Node.js and Vite are needed to build/install the app, but not to run it.

```bash
scripts/install.sh
/home/rog/.local/bin/devorchestrator-ai
```

Open <http://127.0.0.1:7860>. In Settings, enter the local API token from `~/.local/share/devorchestrator-ai/api-token`. This token is generated locally, is only for access to this local app, and is unrelated to OpenAI API keys or billing. Keep the file private. If it was rotated, enter the new token in the dashboard.

Stop the installed app with:

```bash
/home/rog/.local/share/devorchestrator-ai/app/scripts/stop.sh
```

Launching a second copy while the installed launcher is active exits without starting another server. The launcher binds to `127.0.0.1`; it does not expose the app publicly.

## Codex and execution status

The app detects the installed Codex CLI and checks its official `codex login status`. The verified local account uses ChatGPT subscription authentication; no OpenAI API key or paid API execution is required or enabled. Authentication status is separate from execution security: autonomous Codex execution remains blocked because host-file and credential isolation are not verified. GitHub communication and publishing remain disabled by default.

## Development

```bash
scripts/setup.sh
scripts/test.sh
scripts/status.sh
```

See [installation](docs/INSTALLATION.md), [implementation status](docs/IMPLEMENTATION_STATUS.md), [architecture](docs/ARCHITECTURE.md), and [security](docs/SECURITY.md).
