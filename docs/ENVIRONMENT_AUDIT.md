# Environment audit — 2026-11-26

- Host: Ubuntu Linux 7.3.0-11-generic, x86_64.
- Python 3.14.8; Node.js 24.19.0; npm 11.16.0; uv and pip3 available.
- Git 2.55.0. GitHub CLI 2.46.0, authenticated as UdayaSri0 through keyring; token contents were not inspected.
- Codex CLI 0.172.0, `codex login status` reports ChatGPT login. Installed CLI exposes `exec --json`, `--output-schema`, `-C`, `-s`, `-m`, `exec resume`, `review`, `app-server` (experimental), and `mcp`. Authenticated status does not prove a live execution can finish.
- `OPENAI_API_KEY` is absent; paid API mode must remain off.
- 72 GiB storage available; 29 GiB memory available at audit. TCP port 7860 not listening.
- Orchestrator repository initially contained only `.git` and `.gitattributes`, on `main`.
- `~/Documents/GitHub/g-helper-linux` exists on `Dev`; local `main` branch exists. Its repository was inspected read-only and must not be used for destructive tests.
- `apt`, npm, uv and cargo available. Docker CLI not found.

## Integration references

- [Codex CLI](https://github.com/openai/codex)
- [Codex documentation](https://developers.openai.com/learn/codex)
- [Codex as a platform](https://developers.openai.com/blog/codex-as-a-platform)
- [MCP specification](https://modelcontextprotocol.io/)

Only installed CLI capabilities are claimed above. Application adapters require their own execution verification.
