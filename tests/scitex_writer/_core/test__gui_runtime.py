#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: src/scitex_writer/_core/_gui_runtime.py

"""Tests for the GUI runtime-state module (state file, pid checks, stop)."""

import os
import socket
import subprocess
import sys

import pytest

from scitex_writer._core import _gui_runtime

#: How long a process started here may take to start or to end. It only catches a
#: hang: each wait returns when the process has ended. 5 s were not enough for
#: ``python -c pass`` on a busy machine. The processes to be stopped live 600 s, so
#: none of them ends by itself while a test waits.
HANG_BOUND_S = 60.0


@pytest.fixture
def state_file(tmp_path):
    return tmp_path / "gui.json"


def test_read_state_missing_returns_none(state_file):
    # Arrange
    # (state_file is never created)
    # Act
    result = _gui_runtime.read_state(state_file)
    # Assert
    assert result is None


def test_read_state_corrupt_returns_none(state_file):
    # Arrange
    state_file.write_text("{not json")
    # Act
    result = _gui_runtime.read_state(state_file)
    # Assert
    assert result is None


def test_write_state_roundtrips_fields(state_file):
    # Arrange
    _gui_runtime.write_state(123, 31298, "127.0.0.1", "/proj", state_file)
    # Act
    state = _gui_runtime.read_state(state_file)
    # Assert
    assert (state["pid"], state["port"], state["host"], state["project"]) == (
        123,
        31298,
        "127.0.0.1",
        "/proj",
    )


def test_write_state_records_started_at(state_file):
    # Arrange
    _gui_runtime.write_state(123, 31298, "127.0.0.1", "/proj", state_file)
    # Act
    state = _gui_runtime.read_state(state_file)
    # Assert
    assert state["started_at"]


def test_clear_state_is_idempotent(state_file):
    # Arrange
    _gui_runtime.clear_state(state_file)
    # Act
    _gui_runtime.clear_state(state_file)
    # Assert
    assert not state_file.exists()


def test_pid_alive_true_for_own_process():
    # Arrange
    pid = os.getpid()
    # Act
    alive = _gui_runtime.pid_alive(pid)
    # Assert
    assert alive


def test_pid_alive_false_for_invalid_pid():
    # Arrange
    pid = -1
    # Act
    alive = _gui_runtime.pid_alive(pid)
    # Assert
    assert not alive


def test_pid_alive_false_for_exited_child():
    # Arrange
    child = subprocess.Popen([sys.executable, "-c", ""])
    child.wait()
    # Act
    alive = _gui_runtime.pid_alive(child.pid)
    # Assert
    assert not alive


def test_status_missing_state_reports_not_running(state_file):
    # Arrange
    # (state_file is never created)
    # Act
    result = _gui_runtime.status(state_file)
    # Assert
    assert result == {"running": False}


def test_status_live_pid_reports_running_url(state_file):
    # Arrange
    _gui_runtime.write_state(os.getpid(), 31298, "127.0.0.1", "/proj", state_file)
    # Act
    result = _gui_runtime.status(state_file)
    # Assert
    assert result["url"] == "http://127.0.0.1:31298"


def test_status_does_not_interrupt_the_running_process(state_file):
    # Arrange
    with subprocess.Popen(
        [sys.executable, "-I", "-S", "-c", "print(input())"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as child:
        try:
            _gui_runtime.write_state(child.pid, 31298, "127.0.0.1", None, state_file)
            # Act
            result = _gui_runtime.status(state_file)
            output, _ = child.communicate("still running\n", timeout=15)
        finally:
            if child.poll() is None:
                child.kill()

    # Assert
    assert (result["running"], child.returncode, output) == (True, 0, "still running\n")


def test_status_dead_pid_self_heals_state(state_file):
    # Arrange
    child = subprocess.Popen([sys.executable, "-c", ""])
    child.wait()
    _gui_runtime.write_state(child.pid, 31298, "127.0.0.1", "/proj", state_file)
    # Act
    result = _gui_runtime.status(state_file)
    # Assert
    assert result["stale_state_cleared"] and not state_file.exists()


def test_stop_without_state_is_idempotent(state_file):
    # Arrange
    # (state_file is never created)
    # Act
    result = _gui_runtime.stop(state_file)
    # Assert
    assert result == {"stopped": False, "running": False}


def test_stop_terminates_recorded_process(state_file):
    # Arrange
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    _gui_runtime.write_state(child.pid, 31298, "127.0.0.1", "/proj", state_file)
    # Act
    result = _gui_runtime.stop(state_file, timeout=HANG_BOUND_S)
    child.wait(timeout=HANG_BOUND_S)
    # Assert
    assert result["stopped"] and result["terminated"]


def test_stop_clears_state_file(state_file):
    # Arrange
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    _gui_runtime.write_state(child.pid, 31298, "127.0.0.1", "/proj", state_file)
    # Act
    _gui_runtime.stop(state_file, timeout=HANG_BOUND_S)
    child.wait(timeout=HANG_BOUND_S)
    # Assert
    assert not state_file.exists()


# =========================================================================
# port_holder — reads /proc, so the "who has my port" hint survives in a
# container with no `ss` and no `lsof` (the old shell-out silently returned
# nothing there, which is exactly where the operator needs the hint most).
# =========================================================================


@pytest.fixture
def listening_socket():
    """A real LISTEN socket on an OS-assigned port, held by THIS process."""
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    yield sock
    sock.close()


def test_port_holder_finds_our_own_listening_pid(listening_socket):
    # Arrange
    port = listening_socket.getsockname()[1]
    # Act
    holder = _gui_runtime.port_holder(port)
    # Assert
    assert holder["pid"] == os.getpid()


def test_port_holder_reports_the_process_name(listening_socket):
    # Arrange
    port = listening_socket.getsockname()[1]
    # Act
    holder = _gui_runtime.port_holder(port)
    # Assert
    assert holder["name"]


def test_port_holder_returns_none_when_port_is_free():
    # Arrange
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    free_port = probe.getsockname()[1]
    probe.close()
    # Act
    holder = _gui_runtime.port_holder(free_port)
    # Assert
    assert holder is None


# =========================================================================
# terminate — reclaim the port from an ORPHANED editor of ours.
#
# The state file only knows about editors that shut down cleanly. One killed
# with SIGKILL, or left by a crashed shell, still HOLDS THE PORT while being
# invisible to status() — so `gui serve --force` used to refuse on the very
# orphan it exists to clear. The operator hit exactly this.
# =========================================================================


def test_terminate_kills_a_live_process(state_file):
    # Arrange
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    # Act
    _gui_runtime.terminate(child.pid, timeout=HANG_BOUND_S)
    # Assert
    assert not _gui_runtime.pid_alive(child.pid)


def test_terminate_reports_success_when_the_process_is_gone(state_file):
    # Arrange
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    # Act
    result = _gui_runtime.terminate(child.pid, timeout=HANG_BOUND_S)
    # Assert
    assert result is True


def test_terminate_is_idempotent_on_an_already_dead_pid(state_file):
    # Arrange
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait(timeout=HANG_BOUND_S)
    # Act
    result = _gui_runtime.terminate(child.pid)
    # Assert
    assert result is True
