import asyncio
import os
import threading
import time
from pathlib import Path

import pytest

from app.process_manager import IsolationUnavailable, run_process


def run(args, cwd, **kwargs):
    return asyncio.run(run_process(args, cwd=cwd, **kwargs))


def test_isolated_process_cannot_read_other_files_or_write_worktree(tmp_path):
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    outside = tmp_path / "private.txt"
    outside.write_text("private")
    script = worktree / "test_isolation.py"
    script.write_text("""from pathlib import Path
import socket
print('outside=' + str(Path('""" + str(outside) + """').exists()))
try:
    Path('/workspace/new.txt').write_text('bad')
    print('write=allowed')
except OSError:
    print('write=denied')
try:
    socket.create_connection(('127.0.0.1', 8000), timeout=0.2)
    print('network=allowed')
except OSError:
    print('network=denied')
""")
    result = run(["python3", "test_isolation.py"], worktree, isolation="required")
    assert result.status == "succeeded"
    assert "outside=False" in result.stdout
    assert "write=denied" in result.stdout
    assert "network=denied" in result.stdout
    assert not (worktree / "new.txt").exists()


def test_required_isolation_fails_closed_when_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr("app.process_manager.shutil.which", lambda _: None)
    with pytest.raises(IsolationUnavailable):
        run(["python3", "-c", "print(1)"], tmp_path, isolation="required")


def test_isolated_validation_hides_host_sentinel_and_symlink_escape(tmp_path):
    worktree = tmp_path / "candidate"
    worktree.mkdir()
    sentinel = tmp_path / "synthetic-credential"
    sentinel.write_text("fixture-only")
    (worktree / "escape").symlink_to(sentinel)
    script = worktree / "test_boundary.py"
    script.write_text("""import os
from pathlib import Path
print('link_read=' + str(Path('/workspace/escape').exists()))
print('host_read=' + str(Path('""" + str(sentinel) + """').exists()))
print('shared_tmp=' + str(Path('/tmp/devorch-phase2d-host-sentinel').exists()))
print('ssh_agent=' + str('SSH_AUTH_SOCK' in os.environ))
print('home=' + os.environ['HOME'])
""")
    before = script.read_bytes()
    result = run(["python3", "test_boundary.py"], worktree, isolation="required")
    assert result.returncode == 0
    assert "link_read=False" in result.stdout
    assert "host_read=False" in result.stdout
    assert "shared_tmp=False" in result.stdout
    assert "ssh_agent=False" in result.stdout
    assert "home=/tmp" in result.stdout
    assert script.read_bytes() == before


def test_streaming_output_redacts_secrets_and_caps_output(tmp_path):
    chunks = []
    async def exercise():
        return await run_process(["python3", "-c", "import os,sys; x=os.environ['TEST_SECRET']; sys.stdout.write(x[:3]); sys.stdout.flush(); sys.stdout.write(x[3:]+'x'*100); sys.stdout.flush()"], cwd=tmp_path, secrets=["SECRET123"], extra_env={"TEST_SECRET": "SECRET123"}, output_limit=20, on_output=lambda stream, text: chunks.append((stream, text)))
    result = asyncio.run(exercise())
    assert result.status == "succeeded" and result.truncated
    assert "SECRET123" not in result.stdout
    assert "SECRET123" not in "".join(value for _, value in chunks)
    assert "[REDACTED]" in result.stdout
    assert len(result.stdout) <= 20


def test_timeout_terminates_child_process_group(tmp_path):
    child_pid = tmp_path / "child.pid"
    script = tmp_path / "spawn.py"
    script.write_text("""import subprocess,time
from pathlib import Path
child=subprocess.Popen(['sleep','30'])
Path('child.pid').write_text(str(child.pid))
time.sleep(30)
""")
    result = run(["python3", "spawn.py"], tmp_path, timeout=0.5, grace_seconds=0.1)
    assert result.timed_out
    pid = int(child_pid.read_text())
    for _ in range(30):
        proc = Path(f"/proc/{pid}/stat")
        if not proc.exists() or proc.read_text().split()[2] == "Z":
            break
        time.sleep(0.05)
    else:
        pytest.fail("Child process survived timeout")


def test_thread_cancellation_terminates_process(tmp_path):
    cancel = threading.Event()
    async def exercise():
        task = asyncio.create_task(run_process(["sleep", "30"], cwd=tmp_path, cancel_event=cancel))
        await asyncio.sleep(0.1)
        cancel.set()
        return await task
    result = asyncio.run(exercise())
    assert result.cancelled
    assert result.duration_seconds < 3
    assert result.execution_id
