"""Instant app liveness and teardown.

A runtime is 'running' only while it really is; a reused PID is never signalled; a failed start
leaves nothing behind; and stop ends the whole process group."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from agent_aidf import instant_apps
from agent_aidf.instant_apps import (
    RUNTIME_STATE_FILENAME,
    create_instant_app,
    load_instant_app_runtime,
    run_instant_app,
    stop_instant_app,
)

pytestmark = pytest.mark.skipif(
    not Path("/proc/self/stat").exists(), reason="the liveness check reads /proc"
)


@pytest.fixture
def sleeper():
    """A throwaway process to stand in for a recorded PID. Never the test process itself."""
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    yield proc
    proc.kill()
    proc.wait()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / ".kaidf"
    root.mkdir()
    (root / "README.md").write_text("# Demo\n", encoding="utf-8")
    create_instant_app(root, app_id="live-app", mode="persistent", kind="web")
    return root


def _wait_until(predicate, timeout_s: float = 3.0) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def _gone(pid: int) -> bool:
    return instant_apps._process_identity(pid) is None


def test_a_reused_pid_is_never_signalled(repo: Path, sleeper, monkeypatch) -> None:
    # The recorded identity does not match this process, so it is a reused PID, not the app.
    state = {
        "app_id": "live-app",
        "status": "running",
        "pid": sleeper.pid,
        "port": None,
        "command": [],
        "log_path": str(repo / "apps" / "live-app" / "app-runtime.log"),
        "identity": "not-this-process",
    }
    (repo / "apps" / "live-app" / RUNTIME_STATE_FILENAME).write_text(
        json.dumps(state), encoding="utf-8"
    )
    signalled: list[tuple[int, int]] = []
    monkeypatch.setattr(os, "kill", lambda pid, sig: signalled.append((pid, sig)))
    monkeypatch.setattr(os, "killpg", lambda pid, sig: signalled.append((pid, sig)))

    try:
        loaded = load_instant_app_runtime(repo, "live-app")
        stop_instant_app(repo, "live-app")
        assert loaded is not None and loaded.status == "dead"
        assert signalled == []
    finally:
        # Restore the real signal functions before the fixture ends the throwaway process.
        monkeypatch.undo()


def test_a_running_app_whose_process_is_killed_reports_dead(repo: Path) -> None:
    runtime = run_instant_app(repo, "live-app")
    try:
        assert load_instant_app_runtime(repo, "live-app").status == "running"

        os.killpg(runtime.pid, signal.SIGKILL)

        assert _wait_until(lambda: load_instant_app_runtime(repo, "live-app").status == "dead")
    finally:
        stop_instant_app(repo, "live-app")


def test_a_start_that_exits_early_is_failed_and_leaves_no_process(repo: Path) -> None:
    (repo / "apps" / "live-app" / "main.py").write_text("raise SystemExit(3)\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="exited with code 3"):
        run_instant_app(repo, "live-app")

    loaded = load_instant_app_runtime(repo, "live-app")
    assert loaded is not None
    assert loaded.status == "failed"
    assert loaded.pid is None


def test_stop_ends_the_whole_process_group_including_children(repo: Path) -> None:
    child_file = repo / "apps" / "live-app" / "child.pid"
    (repo / "apps" / "live-app" / "main.py").write_text(
        "\n".join(
            [
                "import os, subprocess, sys",
                "from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler",
                "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])",
                f"open({str(child_file)!r}, 'w').write(str(child.pid))",
                "ThreadingHTTPServer(('127.0.0.1', int(os.environ['INSTANT_APP_PORT'])),",
                "    SimpleHTTPRequestHandler).serve_forever()",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    runtime = run_instant_app(repo, "live-app")
    assert _wait_until(child_file.exists)
    child_pid = int(child_file.read_text(encoding="utf-8"))
    assert not _gone(child_pid)

    stopped = stop_instant_app(repo, "live-app")

    assert stopped.status == "stopped"
    assert _wait_until(lambda: _gone(runtime.pid))
    assert _wait_until(lambda: _gone(child_pid))


def test_a_running_record_without_identity_is_never_trusted(repo: Path, sleeper) -> None:
    state = {
        "app_id": "live-app",
        "status": "running",
        "pid": sleeper.pid,
        "port": 1,
        "command": [],
        "log_path": str(repo / "apps" / "live-app" / "app-runtime.log"),
    }
    (repo / "apps" / "live-app" / RUNTIME_STATE_FILENAME).write_text(
        json.dumps(state), encoding="utf-8"
    )

    loaded = load_instant_app_runtime(repo, "live-app")

    assert loaded is not None and loaded.status == "dead"
    assert sleeper.poll() is None  # the recorded process was not signalled
