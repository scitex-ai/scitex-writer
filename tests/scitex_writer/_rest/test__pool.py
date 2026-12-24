#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: src/scitex_writer/_rest/_pool.py

"""The spool and the worker: pick order, janitor, and a real sandboxed compile.

The compile tests start the REAL worker (``_pool.py``) as a subprocess and let
it run latexmk; nothing about TeX is mocked. They skip, saying why, on a
machine with neither a TeX installation nor the writer TeX Live SIF.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest

from scitex_writer._rest import _pool

from ._support import HELLO, NO_TEX, worker_command

TEX = pytest.mark.skipif(worker_command("/nonexistent") is None, reason=NO_TEX)

#: Dockerfile.compile-worker's build-time smoke script; its SOURCE is the
#: Japanese document both it and the test below compile.
JA_SMOKE = (
    Path(__file__).resolve().parents[3]
    / "scripts"
    / "containers"
    / "compile_worker_smoke_japanese.py"
)
#: What that source needs: CJKutf8 (latex-cjk-common) and the Wadalab ``min``
#: font (latex-cjk-japanese-wadalab).
JA_FILES = ("CJKutf8.sty", "c70min.fd")


def _japanese_tex_missing() -> str | None:
    """Why the worker's TeX cannot compile Japanese here, or None if it can."""
    command = worker_command("/nonexistent")
    if command is None:
        return NO_TEX
    prefix = (
        command[: command.index("/usr/bin/python3")]
        if command[0] == "apptainer"
        else []
    )
    try:
        found = subprocess.run(
            [*prefix, "kpsewhich", *JA_FILES],
            capture_output=True,
            text=True,
            timeout=60,
        ).stdout.split()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"kpsewhich could not run: {exc}"
    if len(found) < len(JA_FILES):
        return (
            f"the TeX installation lacks {' / '.join(JA_FILES)} "
            "(apt: latex-cjk-common latex-cjk-japanese-wadalab)"
        )
    return None


JA_MISSING = _japanese_tex_missing()
#: The families the article layout profiles name (fonts-noto-cjk).
NOTO_CJK_JP = ("Noto Serif CJK JP", "Noto Sans CJK JP")


def _japanese_xetex_missing() -> str | None:
    """Why this host cannot run the XeLaTeX Japanese document, or None."""
    for tool in ("latexmk", "xelatex", "fc-list"):
        if shutil.which(tool) is None:
            return f"{tool} is not on PATH (apt: texlive-xetex latexmk fontconfig)"
    families = subprocess.run(
        ["fc-list", ":", "family"], capture_output=True, text=True, timeout=60
    ).stdout
    missing = [f for f in NOTO_CJK_JP if f not in families]
    if missing:
        return f"fonts {missing} are not installed (apt: fonts-noto-cjk)"
    return None


JA_XETEX_MISSING = _japanese_xetex_missing()


def _smoke():
    spec = importlib.util.spec_from_file_location("_ja_smoke", JA_SMOKE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _japanese_source() -> bytes:
    return _smoke().SOURCES["pdflatex"]


def _record(job_id, klass, created, **extra):
    record = {
        "id": job_id,
        "owner": "o",
        "pool": "member",
        "priority_class": klass,
        "state": "queued",
        "main": "main.tex",
        "created_at": created,
        "updated_at": created,
        "wall_seconds": 120.0,
        "max_pages": 50,
        "max_pdf_bytes": 20_000_000,
    }
    record.update(extra)
    return record


def _enqueue(spool, record, source=HELLO, pool="member"):
    _pool.submit(spool, pool, record, [("main.tex", source)])


def test_paid_jobs_are_claimed_before_older_member_jobs(tmp_path):
    # Arrange
    _enqueue(tmp_path, _record("m" * 22, "member", "2026-01-01T00:00:00Z"))
    _enqueue(tmp_path, _record("p" * 22, "paid", "2026-01-02T00:00:00Z"))
    root = _pool.pool_dir(tmp_path, "member")
    # Act
    claimed = _pool.claim(root)
    # Assert
    assert claimed[1]["id"] == "p" * 22


def test_a_claimed_job_moves_to_running(tmp_path):
    # Arrange
    _enqueue(tmp_path, _record("m" * 22, "member", "2026-01-01T00:00:00Z"))
    root = _pool.pool_dir(tmp_path, "member")
    # Act
    _pool.claim(root)
    # Assert
    assert (root / "running" / ("m" * 22)).is_dir()


def test_the_janitor_deletes_expired_outputs(tmp_path):
    # Arrange
    root = _pool.pool_dir(tmp_path, "public")
    done = root / "done" / ("d" * 22)
    done.mkdir()
    old = _pool.iso(_pool.utcnow() - timedelta(hours=1))
    _pool.write_json(
        done / "job.json", _record("d" * 22, "public", old, expires_at=old)
    )
    # Act
    _pool.janitor(root)
    # Assert
    assert not done.exists()


def test_the_janitor_fails_a_job_a_dead_worker_left_running(tmp_path):
    # Arrange
    root = _pool.pool_dir(tmp_path, "public")
    running = root / "running" / ("r" * 22)
    running.mkdir()
    old = _pool.iso(_pool.utcnow() - timedelta(hours=1))
    _pool.write_json(running / "job.json", _record("r" * 22, "public", old))
    # Act
    _pool.janitor(root)
    # Assert
    record = _pool.read_json(root / "done" / ("r" * 22) / "job.json")
    assert (record["state"], record["error"]["code"]) == (
        "failed",
        "writer.internal_error",
    )


def test_a_job_id_that_is_not_a_token_is_never_looked_up(tmp_path):
    # Arrange
    # Act
    found = _pool.find_job(tmp_path, "../../etc")
    # Assert
    assert found is None


def test_the_tex_environment_disables_shell_escape(tmp_path):
    # Arrange
    # Act
    env = _pool.tex_env(tmp_path)
    # Assert
    assert (env["shell_escape"], env["openin_any"], env["openout_any"]) == (
        "f",
        "p",
        "p",
    )


def _run_once(spool, record, source):
    _enqueue(spool, record, source, pool="public")
    subprocess.run(worker_command(spool, "public", "--once"), timeout=300, check=True)
    return _pool.read_json(spool / "public" / "done" / record["id"] / "job.json")


@TEX
def test_the_worker_compiles_hello_world(tmp_path):
    # Arrange
    record = _record("h" * 22, "public", _pool.iso(_pool.utcnow()), pool="public")
    # Act
    done = _run_once(tmp_path, record, HELLO)
    # Assert
    assert (done["state"], done["result"]["pages"]) == ("succeeded", 1)


@pytest.mark.skipif(JA_MISSING is not None, reason=str(JA_MISSING))
def test_the_worker_compiles_a_japanese_document(tmp_path):
    # Arrange: the document Dockerfile.compile-worker's build smoke compiles.
    record = _record("j" * 22, "public", _pool.iso(_pool.utcnow()), pool="public")
    # Act
    done = _run_once(tmp_path, record, _japanese_source())
    # Assert
    assert (done["state"], (done.get("result") or {}).get("pages")) == (
        "succeeded",
        1,
    ), done


@pytest.mark.skipif(JA_XETEX_MISSING is not None, reason=str(JA_XETEX_MISSING))
def test_the_worker_compiles_a_japanese_document_with_xelatex_and_noto_cjk():
    # Arrange: the XeLaTeX + Noto CJK JP document of the image's build smoke,
    # run as the worker runs it (through the worker when it honours a job's
    # program, else with its confined flags and environment in -pdfxe mode).
    smoke = _smoke()
    # Act
    job = smoke.compile_japanese(Path(_pool.__file__), "xelatex")
    # Assert
    assert smoke.failure(job) is None, job.get("log_tail")


@TEX
def test_shell_escape_is_really_off_in_the_worker(tmp_path):
    # Arrange: bypass validation; the source tries to create a file via a shell.
    marker = tmp_path / "pwned"
    source = (
        b"\\documentclass{article}\\begin{document}x"
        b"\\immediate\\write18{touch " + str(marker).encode() + b"}"
        b"\\end{document}\n"
    )
    record = _record("s" * 22, "public", _pool.iso(_pool.utcnow()), pool="public")
    # Act
    done = _run_once(tmp_path, record, source)
    # Assert: TeX saw the request and refused it; the file was not created.
    log = (tmp_path / "public" / "done" / record["id"] / "log.txt").read_text()
    assert (done["state"], ")...disabled." in log, marker.exists()) == (
        "succeeded",
        True,
        False,
    )


@TEX
def test_too_many_pages_fail_with_limits_exceeded(tmp_path):
    # Arrange
    source = b"\\documentclass{article}\\begin{document}a\\newpage b\\end{document}\n"
    created = _pool.iso(_pool.utcnow())
    record = _record("l" * 22, "public", created, pool="public", max_pages=1)
    # Act
    done = _run_once(tmp_path, record, source)
    # Assert
    assert (done["error"]["code"], done["error"]["limit"]) == (
        "writer.limits_exceeded",
        "max_pages",
    )


def test_the_worker_parser_accepts_a_container_command():
    # Arrange
    command = ["--spool", "/spool", "--pool", "member"]
    # Act
    args = _pool.build_parser().parse_args(command)
    # Assert
    assert (args.spool, args.pool) == ("/spool", "member")


def test_the_worker_parser_rejects_a_repeated_interpreter_and_file():
    # Arrange
    command = ["python3", "/scitex-writer/_pool.py", "--spool", "/spool"]
    # Act
    # Assert
    with pytest.raises(SystemExit):
        _pool.build_parser().parse_args(command)
