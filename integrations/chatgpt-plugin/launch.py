"""Launch the existing local MCP bridge from an explicit DevOrchestrator checkout."""
import os
import stat
from pathlib import Path

plugin_root = Path(__file__).resolve().parent
repo = Path(os.environ.get("DEVORCH_REPO_ROOT", str(plugin_root.parents[1]))).expanduser().resolve()
bridge = repo / "bridge" / "server.py"
python = repo / "backend" / ".venv" / "bin" / "python"
if not bridge.is_file() or not python.is_file():
    raise SystemExit("Set DEVORCH_REPO_ROOT to a checkout with bridge/server.py and backend/.venv")
if not os.environ.get("DEVORCH_TOKEN"):
    data_dir = Path(os.environ.get("DEVORCH_DATA_DIR", str(Path.home() / ".local/share/devorchestrator-ai"))).expanduser()
    token_file = data_dir / "api-token"
    try:
        info = token_file.stat()
        if info.st_uid != os.getuid() or not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
            raise SystemExit("Local API token file must be owned by this user and mode 600")
        token = token_file.read_text().strip()
    except OSError as exc:
        raise SystemExit("Local API token file is unavailable") from exc
    if not token:
        raise SystemExit("Local API token file is empty")
    os.environ["DEVORCH_TOKEN"] = token
os.environ["DEVORCH_MCP_WRITES"] = "false"
os.execv(str(python), [str(python), str(bridge)])
