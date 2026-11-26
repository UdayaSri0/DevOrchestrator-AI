#!/usr/bin/env python3
"""Foreground lifecycle manager for the two local DevOrchestrator services.

Service PID records include Linux process start times and command lines. A PID alone is
never enough authority to signal a process. Children run in separate process groups.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("DEVORCH_DATA_DIR", str(Path.home() / ".local/share/devorchestrator-ai"))).expanduser().resolve()
RECORDS = {name: DATA / f"{name}.pid.json" for name in ("backend", "frontend")}
LEGACY = DATA / "run.pid"


def ports() -> tuple[int, int]:
    try:
        ui = int(os.environ.get("DEVORCH_PORT", "7860"))
        api = int(os.environ.get("DEVORCH_BACKEND_PORT", "8000"))
    except ValueError as exc:
        raise ValueError("Ports must be integers") from exc
    if not (1 <= ui <= 65535 and 1 <= api <= 65535) or ui == api:
        raise ValueError("Ports must be distinct and between 1 and 65535")
    return ui, api


def proc_info(pid: int) -> dict | None:
    try:
        base = Path("/proc") / str(pid)
        stat = (base / "stat").read_text()
        fields = stat[stat.rfind(")") + 2 :].split()
        return {
            "pid": pid,
            "uid": (base / "status").stat().st_uid,
            "pgid": int(fields[2]),
            "start_time": fields[19],
            "cmdline": (base / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace").strip(),
            "state": fields[0],
        }
    except (FileNotFoundError, PermissionError, ProcessLookupError, IndexError, ValueError):
        return None


def read_record(name: str) -> dict | None:
    try:
        value = json.loads(RECORDS[name].read_text())
        if value.get("service") != name or value.get("root") != str(ROOT):
            return None
        return value
    except (OSError, json.JSONDecodeError, AttributeError):
        return None


def verified(name: str) -> dict | None:
    record = read_record(name)
    if not record:
        return None
    try:
        pid = int(record["pid"])
    except (KeyError, TypeError, ValueError):
        return None
    current = proc_info(pid)
    if not current or current["state"] == "Z":
        return None
    if (current["uid"] != os.getuid() or current["pgid"] != pid
            or str(current["start_time"]) != str(record.get("start_time"))
            or current["cmdline"] != record.get("cmdline")):
        return None
    marker = "app.main:app" if name == "backend" else "vite/bin/vite.js"
    return current if marker in current["cmdline"] else None


def write_record(name: str, proc: subprocess.Popen[str]) -> None:
    deadline = time.monotonic() + 3
    info = proc_info(proc.pid)
    while (not info or not info["cmdline"] or ("app.main:app" if name == "backend" else "vite/bin/vite.js") not in info["cmdline"]) and time.monotonic() < deadline:
        time.sleep(0.02)
        info = proc_info(proc.pid)
    if not info or info["pgid"] != proc.pid or not info["cmdline"]:
        raise RuntimeError(f"Could not verify {name} process identity")
    record = {"service": name, "root": str(ROOT), "pid": proc.pid,
              "start_time": info["start_time"], "cmdline": info["cmdline"],
              "created_at": time.time()}
    temp = RECORDS[name].with_suffix(".tmp")
    with temp.open("w") as out:
        os.chmod(temp, 0o600)
        json.dump(record, out)
        out.flush()
        os.fsync(out.fileno())
    os.replace(temp, RECORDS[name])


def port_free(port: int) -> bool:
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def conflict_detail(port: int) -> str:
    result = subprocess.run(["ss", "-ltnp", f"( sport = :{port} )"], capture_output=True, text=True, timeout=3)
    lines = [line.strip() for line in result.stdout.splitlines()[1:] if line.strip()]
    return lines[0] if lines else "listener identity unavailable (inspect with ss -ltnp)"


def cleanup_stale() -> None:
    for name, record in RECORDS.items():
        if record.exists() and not verified(name):
            print(f"Removing stale or invalid {name} PID record.")
            record.unlink(missing_ok=True)
    if LEGACY.exists():
        try:
            old_pids = [int(value) for value in LEGACY.read_text().split()]
        except (OSError, ValueError):
            old_pids = []
        if old_pids and all(proc_info(pid) is None for pid in old_pids):
            LEGACY.unlink(missing_ok=True)
            print("Removed stale legacy run.pid record.")


def terminate(name: str, grace: float = 5.0) -> bool:
    info = verified(name)
    if not info:
        return False
    pid = info["pid"]
    print(f"Stopping {name} process group {pid}.")
    try:
        os.killpg(pid, signal.SIGTERM)
    except ProcessLookupError:
        return True
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline:
        if not verified(name):
            return True
        time.sleep(0.1)
    # Recheck identity immediately before escalation.
    if verified(name):
        os.killpg(pid, signal.SIGKILL)
    return True


def stop() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    found = False
    for name in ("frontend", "backend"):
        found = terminate(name) or found
        RECORDS[name].unlink(missing_ok=True)
    cleanup_stale()
    if LEGACY.exists():
        print("Legacy run.pid exists. It may belong to a suspended old startup job.")
        print("Use `jobs -l`, then `fg` and Ctrl+C in its original terminal; inspect `ss -ltnp` before any manual kill.")
    if not found:
        print("No verified script-managed services were running.")
    return 0


def ready(port: int, path: str, timeout: float = 15) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urlopen(f"http://127.0.0.1:{port}{path}", timeout=0.4) as response:
                if response.status < 500:
                    return True
        except HTTPError as exc:
            if exc.code in (401, 403):  # Authenticated health route is reachable.
                return True
        except (URLError, TimeoutError):
            pass
        time.sleep(0.1)
    return False


def start(open_browser: bool = False) -> int:
    try:
        ui_port, api_port = ports()
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if not (ROOT / "backend/.venv/bin/uvicorn").is_file() or not (ROOT / "frontend/node_modules/vite/bin/vite.js").is_file():
        print("Dependencies missing. Run scripts/setup.sh first.", file=sys.stderr)
        return 2
    DATA.mkdir(parents=True, exist_ok=True)
    os.chmod(DATA, 0o700)
    cleanup_stale()
    active = [name for name in RECORDS if verified(name)]
    if active:
        print(f"Already running: {', '.join(active)}. Use scripts/status.sh or scripts/stop.sh.", file=sys.stderr)
        return 1
    occupied = [p for p in (ui_port, api_port) if not port_free(p)]
    if occupied:
        for p in occupied:
            print(f"Port {p} is occupied: {conflict_detail(p)}", file=sys.stderr)
        if LEGACY.exists():
            print("An older scripts/start.sh job may be suspended. Use `jobs -l`, then `fg` and Ctrl+C in that terminal.", file=sys.stderr)
        print("No unrelated process was stopped. Set DEVORCH_PORT and DEVORCH_BACKEND_PORT to free ports if needed.", file=sys.stderr)
        return 1
    env = os.environ.copy()
    env["DEVORCH_DATA_DIR"] = str(DATA)
    children: dict[str, subprocess.Popen[str]] = {}
    shutting_down = False

    def signal_handler(_signal: int, _frame: object) -> None:
        nonlocal shutting_down
        shutting_down = True

    old_int = signal.signal(signal.SIGINT, signal_handler)
    old_term = signal.signal(signal.SIGTERM, signal_handler)
    try:
        children["backend"] = subprocess.Popen(
            [str(ROOT / "backend/.venv/bin/uvicorn"), "app.main:app", "--app-dir", str(ROOT / "backend"),
             "--host", "127.0.0.1", "--port", str(api_port)], cwd=ROOT, env=env, start_new_session=True)
        write_record("backend", children["backend"])
        if not ready(api_port, "/api/health/public") or children["backend"].poll() is not None:
            raise RuntimeError("Backend failed to become ready")
        children["frontend"] = subprocess.Popen(
            ["node", str(ROOT / "frontend/node_modules/vite/bin/vite.js"), "--host", "127.0.0.1",
             "--port", str(ui_port), "--strictPort"], cwd=ROOT / "frontend", env=env, start_new_session=True)
        write_record("frontend", children["frontend"])
        if not ready(ui_port, "/") or children["frontend"].poll() is not None:
            raise RuntimeError("Frontend failed to become ready")
        print(f"Dashboard: http://127.0.0.1:{ui_port}")
        print(f"Backend API: http://127.0.0.1:{api_port}/api (the API root is not a dashboard)")
        print(f"API token file: {DATA / 'api-token'} (contents hidden)")
        print("Press Ctrl+C to stop. If suspended with Ctrl+Z, resume using `fg` and Ctrl+C, or use scripts/stop.sh.")
        if open_browser:
            try:
                subprocess.Popen(["xdg-open", f"http://127.0.0.1:{ui_port}"], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
            except OSError:
                print("Browser opening failed; use the dashboard URL above.")
        while not shutting_down:
            failed = [(name, proc.returncode) for name, proc in children.items() if proc.poll() is not None]
            if failed:
                if all(not RECORDS[name].exists() for name, _ in failed):
                    return 0  # A verified scripts/stop.sh removed its own records.
                raise RuntimeError(f"Service exited unexpectedly: {failed}")
            time.sleep(0.2)
        return 0
    except (OSError, RuntimeError) as exc:
        print(f"Startup or service failure: {exc}", file=sys.stderr)
        return 1
    finally:
        for name in ("frontend", "backend"):
            terminate(name)
            RECORDS[name].unlink(missing_ok=True)
        signal.signal(signal.SIGINT, old_int)
        signal.signal(signal.SIGTERM, old_term)


def status() -> int:
    try:
        ui_port, api_port = ports()
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    for name, port in (("backend", api_port), ("frontend", ui_port)):
        info = verified(name)
        record = RECORDS[name]
        if info:
            print(f"{name}: running (PID {info['pid']}, port {port})")
        elif record.exists():
            print(f"{name}: stale or invalid PID record; no process will be signalled")
        elif port_free(port):
            print(f"{name}: stopped (port {port} free)")
        else:
            print(f"{name}: port {port} occupied by another or legacy process: {conflict_detail(port)}")
    if LEGACY.exists():
        print("Legacy run.pid detected. If the old start job is suspended, use `jobs -l`, `fg`, then Ctrl+C.")
    return 0


def doctor() -> int:
    for tool in ("python3", "node", "npm", "git", "codex", "ss"):
        found = subprocess.run(["which", tool], capture_output=True).returncode == 0
        print(f"{tool}: {'available' if found else 'missing'}")
    print(f"backend venv: {'available' if (ROOT / 'backend/.venv/bin/uvicorn').is_file() else 'missing'}")
    print(f"frontend dependencies: {'available' if (ROOT / 'frontend/node_modules/vite/bin/vite.js').is_file() else 'missing'}")
    try:
        auth = subprocess.run(["codex", "login", "status"], capture_output=True, timeout=10)
        print(f"Codex login: {'available' if auth.returncode == 0 else 'unavailable'}")
    except (OSError, subprocess.TimeoutExpired):
        print("Codex login: unavailable")
    return status()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("start", "stop", "restart", "status", "doctor"))
    parser.add_argument("--open-browser", action="store_true", help="Open the dashboard with xdg-open")
    args = parser.parse_args()
    if args.command == "start":
        return start(args.open_browser or os.environ.get("DEVORCH_OPEN_BROWSER", "false").lower() == "true")
    if args.command == "stop":
        return stop()
    if args.command == "restart":
        stop()
        return start(args.open_browser or os.environ.get("DEVORCH_OPEN_BROWSER", "false").lower() == "true")
    if args.command == "status":
        return status()
    return doctor()


if __name__ == "__main__":
    raise SystemExit(main())
