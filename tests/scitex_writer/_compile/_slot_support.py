#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A compile slot for the tests: a folder and a real worker process.

The worker runs as this test's own user (the second user needs a container, see
scripts/containers/slot_worker_check.sh) with a small engine in place of the
LaTeX one. No mocks.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from scitex_writer._compile import _slot_worker as worker

_LIFE = (
    "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]);"
    "import _slot_worker as w;"
    "w.serve_one(*map(Path, sys.argv[2:5]), uid=None, wait=20)"
)


def new_slot(folder: Path) -> Path:
    for name in ("in", "out"):
        (folder / name).mkdir(parents=True)
    return folder


def write_script(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    path.chmod(0o755)


def until(condition, what: str, seconds: float = 60) -> None:
    """Wait until *condition* holds; *what* is said when it does not in time.

    The limit only ends a hang: a slow machine may need many seconds.
    """
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(f"not within {seconds:g} s: {what}")
        time.sleep(0.02)


@contextmanager
def workers(slot: Path, engine: Path, work: Path):
    """Workers one after another, as a container's restarts give them.

    Yields a dict: ``process`` is the one that runs now, ``lives`` counts them.
    """
    work.mkdir(parents=True, exist_ok=True)
    folder = os.path.dirname(worker.__file__)
    # Its own copy: a test may change the environment while a worker starts.
    env = dict(os.environ)
    stop, state = threading.Event(), {"process": None, "lives": 0}

    def loop():
        while not stop.is_set():
            command = [sys.executable, "-I", "-c", _LIFE, folder]
            process = subprocess.Popen(
                [*command, str(slot), str(engine), str(work)], env=env
            )
            state["process"], state["lives"] = process, state["lives"] + 1
            while process.poll() is None and not stop.is_set():
                time.sleep(0.02)
            process.kill()
            process.wait()

    thread = threading.Thread(target=loop, daemon=True)
    thread.start()
    try:
        yield state
    finally:
        stop.set()
        thread.join()


# EOF
