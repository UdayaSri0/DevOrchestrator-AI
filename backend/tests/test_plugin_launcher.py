import os
import subprocess
import sys
from pathlib import Path


LAUNCHER = Path(__file__).resolve().parents[2] / 'integrations/chatgpt-plugin/launch.py'


def fixture(tmp_path):
    repo = tmp_path / 'repo'
    bridge = repo / 'bridge/server.py'
    python = repo / 'backend/.venv/bin/python'
    bridge.parent.mkdir(parents=True)
    python.parent.mkdir(parents=True)
    bridge.write_text('')
    python.write_text('#!' + sys.executable + '\nimport os,sys\nassert os.environ.get("DEVORCH_TOKEN") == "fixture-token"\nassert os.environ.get("DEVORCH_MCP_WRITES") == "false"\nprint("launcher-ok")\n')
    python.chmod(0o700)
    data = tmp_path / 'data'
    data.mkdir()
    token = data / 'api-token'
    token.write_text('fixture-token')
    env = os.environ.copy()
    env.update(DEVORCH_REPO_ROOT=str(repo), DEVORCH_DATA_DIR=str(data), DEVORCH_MCP_WRITES='true')
    env.pop('DEVORCH_TOKEN', None)
    return token, env


def test_launcher_uses_private_local_token_and_forces_read_only(tmp_path):
    token, env = fixture(tmp_path)
    token.chmod(0o600)
    result = subprocess.run([sys.executable, str(LAUNCHER)], env=env, capture_output=True, text=True)
    assert result.returncode == 0
    assert result.stdout.strip() == 'launcher-ok'
    assert 'fixture-token' not in result.stdout + result.stderr


def test_launcher_rejects_group_readable_token(tmp_path):
    token, env = fixture(tmp_path)
    token.chmod(0o640)
    result = subprocess.run([sys.executable, str(LAUNCHER)], env=env, capture_output=True, text=True)
    assert result.returncode != 0
    assert 'mode 600' in result.stderr
    assert 'fixture-token' not in result.stdout + result.stderr
