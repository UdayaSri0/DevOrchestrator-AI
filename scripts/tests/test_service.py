import json
import os
import socket
from pathlib import Path

from scripts import service


def isolate_records(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "DATA", tmp_path)
    monkeypatch.setattr(service, "RECORDS", {name: tmp_path / f"{name}.pid.json" for name in ("backend", "frontend")})
    monkeypatch.setattr(service, "LEGACY", tmp_path / "run.pid")


def test_stale_pid_record_removed_without_signalling(tmp_path, monkeypatch):
    isolate_records(tmp_path, monkeypatch)
    record = {"service": "backend", "root": str(service.ROOT), "pid": os.getpid(),
              "start_time": "wrong", "cmdline": "uvicorn app.main:app"}
    service.RECORDS["backend"].write_text(json.dumps(record))
    assert service.verified("backend") is None
    service.cleanup_stale()
    assert not service.RECORDS["backend"].exists()
    assert service.proc_info(os.getpid()) is not None


def test_occupied_port_is_never_signalled(tmp_path, monkeypatch):
    isolate_records(tmp_path, monkeypatch)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        occupied = sock.getsockname()[1]
        with socket.socket() as spare:
            spare.bind(("127.0.0.1", 0))
            free = spare.getsockname()[1]
        monkeypatch.setattr(service, "ports", lambda: (occupied, free))
        assert service.start() == 1
        assert not service.RECORDS["backend"].exists()
        assert not service.RECORDS["frontend"].exists()
        assert not service.port_free(occupied)


def test_stop_is_idempotent(tmp_path, monkeypatch):
    isolate_records(tmp_path, monkeypatch)
    assert service.stop() == 0
    assert service.stop() == 0
