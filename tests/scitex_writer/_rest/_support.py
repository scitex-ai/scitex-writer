#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_rest/_support.py

"""Host pieces for serving the writer API in tests, and the TeX worker runner.

``urlpatterns`` mounts the real plugin through the SDK serving path; the
caller hook knows three keys. ``worker_command`` returns how to start a REAL
compile worker on this machine: the worker file under this interpreter when
``latexmk`` is on PATH, else the same file inside the writer TeX Live SIF
(``scitex-writer containers install texlive``) under apptainer, else None.
"""

from __future__ import annotations

import base64
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

from scitex_sdk.app.api_exec import ApiCaller
from scitex_sdk.app.api_plugin import ApiPluginRef
from scitex_sdk.app.api_serve import InMemoryIdempotencyStore, api_urlpatterns

from scitex_writer._rest import _pool

TOKENS = {"member-key": "member", "paid-key": "paid", "other-key": "member"}
TIER = {
    "writer.compiles.create": {"public": True, "limits": "pdf-compile-public"},
    "writer.jobs.get": {"public": True, "limits": "light"},
    "writer.compiles.get": {"public": True, "limits": "light"},
    "writer.articles.create": {"public": True, "limits": "pdf-compile-public"},
}
HELLO = b"\\documentclass{article}\n\\begin{document}\nHello, world.\n\\end{document}\n"


def caller(request):
    token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if token not in TOKENS:
        return None
    user = SimpleNamespace(username=token, pk=token, is_authenticated=True)
    return ApiCaller(
        user=user, scopes=("*",), via="token", token_id=token, tier=TOKENS[token]
    )


def hooks(spool: Path) -> dict:
    return dict(
        ROOT_URLCONF="_rest._support",
        SCITEX_API_CALLER="_rest._support.caller",
        SCITEX_API_PUBLIC_TIER=TIER,
        # An instance: a dotted class path would build a fresh store per request.
        SCITEX_API_IDEMPOTENCY_STORE=InMemoryIdempotencyStore(),
        SCITEX_API_RATE_LIMITER=None,
        SCITEX_API_METER=None,
        SCITEX_WRITER_COMPILE_SPOOL=str(spool),
        DATA_UPLOAD_MAX_MEMORY_SIZE=28 * 1024 * 1024,
        CACHES={
            "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
        },
    )


def bundle(*files, main="main.tex") -> dict:
    """A request body from ``(path, bytes)`` pairs (default: hello main.tex)."""
    files = files or (("main.tex", HELLO),)
    return {
        "files": [
            {"path": p, "content_base64": base64.b64encode(d).decode()}
            for p, d in files
        ],
        "main": main,
    }


def beat(spool: Path, pool: str = "public") -> Path:
    """A heartbeat file as a live worker writes it (for queue-only tests)."""
    root = _pool.pool_dir(spool, pool)
    path = root / "worker-test.heartbeat"
    path.touch()
    return path


def _sif() -> Path | None:
    raw = os.environ.get("STXW_TEXLIVE_APPTAINER_SIF")
    path = Path(raw) if raw else Path.home() / ".scitex/writer/containers/texlive.sif"
    return path if path.exists() and shutil.which("apptainer") else None


def worker_command(spool: Path, pool: str = "public", *extra) -> list | None:
    script = str(Path(_pool.__file__).resolve())
    args = ["--spool", str(spool), "--pool", pool, *extra]
    if shutil.which("latexmk"):
        return [sys.executable, "-I", script, *args]
    sif = _sif()
    if sif is not None:
        return [
            "apptainer",
            "exec",
            "--cleanenv",
            str(sif),
            "/usr/bin/python3",
            "-I",
            script,
            *args,
        ]
    return None


NO_TEX = "neither latexmk on PATH nor the writer TeX Live SIF under apptainer"


def start_worker(spool: Path, pool: str = "public") -> subprocess.Popen:
    """Start a looping worker and wait for its first heartbeat."""
    proc = subprocess.Popen(
        worker_command(spool, pool, "--poll-interval", "0.2"),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and not _pool.fresh_worker(spool, pool):
        time.sleep(0.2)
    return proc


def stop_worker(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


REF = ApiPluginRef(name="writer", target="scitex_writer._rest:PLUGIN", distribution="")
urlpatterns = api_urlpatterns([REF])

# EOF
