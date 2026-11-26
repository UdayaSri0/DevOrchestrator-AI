"""Launch the existing local MCP bridge from an explicit DevOrchestrator checkout."""
import os
from pathlib import Path

plugin_root = Path(__file__).resolve().parent
repo = Path(os.environ.get("DEVORCH_REPO_ROOT", str(plugin_root.parents[1]))).expanduser().resolve()
bridge = repo / "bridge" / "server.py"
python = repo / "backend" / ".venv" / "bin" / "python"
if not bridge.is_file() or not python.is_file():
    raise SystemExit("Set DEVORCH_REPO_ROOT to a checkout with bridge/server.py and backend/.venv")
if not os.environ.get("DEVORCH_TOKEN"):
    raise SystemExit("Set DEVORCH_TOKEN in the local plugin environment")
os.execv(str(python), [str(python), str(bridge)])
