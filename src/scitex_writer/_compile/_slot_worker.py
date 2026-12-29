#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_slot_worker.py

"""The worker side of a compile slot: one project, one container life.

A host that serves other people's projects does not run the compile engine in
its web process. It gives each compile to a *slot*: a container without network
or credentials that sees one copy of one project (``_slots`` is the host side).

Two users
    The worker is uid 0 with the capabilities SETUID, SETGID and KILL only. The
    engine, and with it everything a project can make run, is ``ENGINE_ID``: it
    can neither signal the worker nor write where the worker's answers are.

Two directories (``<slot>/in`` and ``<slot>/out``)
    ``in`` is written by the host, ``out`` by the worker. The engine may read
    ``in``, which holds its own project and nothing else, and write neither.

Two kinds of job
    ``document``: ``compile.sh`` on the project; the files it made or changed go
    back. ``content``: one piece of LaTeX in the project's preamble (the section
    preview); its own files and ``result.json`` go back (``_slot_content``).

One job
    At its start the worker writes ``out/ready.json`` with a new random name,
    waits for ``in/job-<name>/``, runs it, writes ``out/done-<name>.json``, and
    ENDS once the host has removed the job. The container is restarted by its
    runtime: no process and no file in ``/tmp`` (a tmpfs) survives into the next
    job, whatever the last one did.

Standard library only: it runs as a file under ``python3 -I``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

#: Raised whenever a job or an answer changes its form. The two sides may be
#: different installations; a host gives nothing to a worker of another form.
FORMAT = 1
READY = "ready.json"
#: The worker's sign of life while it has a job.
ALIVE = "alive.json"
#: Short lives in a row, kept from one life to the next.
LIVES = "lives.json"
#: uid and gid of the engine inside the container; nothing else has them.
ENGINE_ID = 2000
POLL_SECONDS = 0.1
#: The worker shows it is alive this often.
BEAT_SECONDS = 3.0
#: How long an answer is kept for the host.
PICKUP_SECONDS = 120.0
#: Docker restarts a container that ended within 10 s with a delay that doubles
#: each time (0.1 s, 0.2 s, ... up to a minute), and at once after a longer
#: life. A few short lives cost nothing; then one is made long enough.
MIN_LIFE_SECONDS = 11.0
SHORT_LIVES = 4
#: Longest a job may ask for, and how much of its output is kept.
MAX_SECONDS = 3600
OUTPUT_BYTES = 2_000_000
#: What a compile may give back.
MAX_FILES = 5000
MAX_BYTES = 300 * 1024**2
#: How deep folders may lie in folders, on the way in and back.
MAX_DEPTH = 40
LIMITS = {
    "RLIMIT_CORE": 0,
    "RLIMIT_FSIZE": 512 * 1024**2,
    "RLIMIT_NOFILE": 4096,
}

NAME = re.compile(r"[0-9a-f]{32}")
DOCUMENT, CONTENT = "document", "content"
DOC_TYPES = ("manuscript", "supplementary", "revision")
DOCUMENT_DIRS = ("01_manuscript", "02_supplementary", "03_revision")
FLAG = re.compile(r"--[a-z][a-z_]{0,30}")
#: The only settings a job may bring.
SETTINGS = re.compile(
    r"SCITEX_WRITER_(?:CLAIMS_PRERENDERED_SHA256|ENGINE|CLEW_PRESENTATION)"
)
#: Folder names of a job, and of the engine's own copy of it.
PROJECT, SNIPPET, MADE = "project", "content", "made"


def write_json(path: Path, data: dict) -> None:
    """Whole or not at all, for a reader in another container."""
    temp = path.with_name(f".{path.name}.tmp")
    temp.write_text(json.dumps(data), encoding="utf-8")
    os.chmod(temp, 0o644)
    os.replace(temp, path)


class Beat:
    """The worker's sign of life in ``out``, at most every ``BEAT_SECONDS``."""

    def __init__(self, outbox: Path, name: str, **more):
        self.outbox, self.name, self.more = outbox, name, more
        self._written = float("-inf")

    def __call__(self, file: str = ALIVE) -> None:
        now = time.monotonic()
        if now - self._written >= BEAT_SECONDS:
            self._written = now
            sign = {"name": self.name, "at": time.time(), "format": FORMAT}
            sign.update(self.more)
            write_json(self.outbox / file, sign)


def copied(source: Path, destination: Path) -> str:
    """Copy one regular file, never through a link; its sha256."""
    seen = hashlib.sha256()
    descriptor = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as reader, open(destination, "xb") as writer:
        if not stat.S_ISREG(os.fstat(reader.fileno()).st_mode):
            raise OSError("not a regular file")
        while chunk := reader.read(1024**2):
            seen.update(chunk)
            writer.write(chunk)
    os.chmod(destination, 0o644)
    return seen.hexdigest()


def regular_files(root: Path, too_deep: list = None):
    """``(relative path, lstat)`` of the regular files below *root*.

    Links are neither followed nor reported, and ``.git`` is not entered, nor a
    folder more than ``MAX_DEPTH`` deep: *too_deep* takes those.
    """
    base = len(Path(root).parts)
    for folder, names, files in os.walk(root, followlinks=False):
        names[:] = sorted(n for n in names if n != ".git")
        if names and len(Path(folder).parts) - base >= MAX_DEPTH:
            if too_deep is not None:
                too_deep.append(folder)
            names[:] = []
        for name in sorted(files):
            path = Path(folder, name)
            try:
                info = path.lstat()
            except OSError:
                continue
            if stat.S_ISREG(info.st_mode):
                yield path.relative_to(root), info


def checked_job(job: dict) -> dict:
    """The job's fields, or ``ValueError``. The host wrote it; it is checked
    because it decides a command line."""
    kind = job.get("kind", DOCUMENT)
    seconds = job.get("timeout")
    if not isinstance(seconds, (int, float)) or not 0 < seconds <= MAX_SECONDS:
        raise ValueError("no usable time limit")
    if kind == CONTENT:
        options = job.get("options")
        if not isinstance(options, dict):
            raise ValueError("no options")
        wanted = {
            "color_mode": ("light", "dark"),
            "latex_program": ("pdflatex", "xelatex"),
            "document": (None, *DOCUMENT_DIRS),
            "in_project": (True, False),
            "keep_aux": (True, False),
        }
        if set(options) != set(wanted) or any(
            options[name] not in allowed for name, allowed in wanted.items()
        ):
            raise ValueError("unknown option")
        return {"kind": kind, "options": options, "timeout": float(seconds)}
    doc_type = job.get("doc_type")
    flags = job.get("flags", [])
    settings = job.get("settings", {})
    if kind != DOCUMENT or doc_type not in DOC_TYPES:
        raise ValueError(f"unknown document {doc_type!r}")
    if not all(isinstance(f, str) and FLAG.fullmatch(f) for f in flags):
        raise ValueError("unknown option")
    if not all(
        SETTINGS.fullmatch(k) and isinstance(v, str) and "\0" not in v
        for k, v in settings.items()
    ):
        raise ValueError("unknown setting")
    return {
        "kind": kind,
        "doc_type": doc_type,
        "flags": flags,
        "settings": settings,
        "timeout": float(seconds),
    }


#: Imports the package this worker belongs to, under ``-I``. An installed one is
#: on the path already, and must not come before the standard library.
_CONTENT = (
    "import sys; sys.argv[1] in sys.path or sys.path.insert(0, sys.argv[1]); "
    "from scitex_writer._compile._slot_content import main; "
    "sys.exit(main(sys.argv[2:]))"
)


def engine_command(engine: Path, base: Path, job: dict) -> list:
    if job["kind"] == CONTENT:
        package = Path(__file__).resolve().parents[2]
        options = json.dumps({**job["options"], "timeout": job["timeout"]})
        return [sys.executable, "-I", "-c", _CONTENT, str(package), str(base), options]
    return ["/bin/bash", str(engine / "compile.sh"), job["doc_type"], *job["flags"]]


def engine_environment(engine: Path, project: Path, job: dict) -> dict:
    """Everything the engine is told; nothing of the worker's own environment
    but where its programs are."""
    home = project.parent / "home"
    env = {name: os.environ[name] for name in ("PATH", "LANG") if name in os.environ}
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    env.setdefault("LANG", "C.UTF-8")
    env.update(job.get("settings", {}))
    env.update(
        HOME=str(home),
        TMPDIR=str(project.parent / "tmp"),
        SCITEX_DIR=str(home / ".scitex"),
        MPLCONFIGDIR=str(home / ".mpl"),
        PYTHONDONTWRITEBYTECODE="1",
        openin_any="p",
        openout_any="p",
        shell_escape="f",
        SCITEX_WRITER_ENGINE_ROOT=str(engine),
        SCITEX_WRITER_PROJECT_ROOT=str(project),
        PROJECT_ROOT=str(project),
        SCITEX_WRITER_LOG_DIR=str(project / "logs"),
        SCITEX_WRITER_PYTHON=sys.executable,
        SCITEX_WRITER_CONFINE_ROOT=str(project),
        SCITEX_WRITER_CONFINE_LINKS="refuse",
        SCITEX_WRITER_CLAIM_SOURCES="project",
        SCITEX_WRITER_CLAIMS_STORE="unavailable",
    )
    if job["kind"] == CONTENT:
        # The preview confines TeX to its own folder (_compile/content.py).
        del env["SCITEX_WRITER_CONFINE_ROOT"]
    return env


def _become_engine(uid):
    def apply():  # between fork and exec
        import resource

        for name, value in LIMITS.items():
            resource.setrlimit(getattr(resource, name), (value, value))
        os.setsid()
        os.umask(0o022)
        if uid is not None:
            os.setgroups([])
            os.setgid(uid)
            os.setuid(uid)

    return apply


def end_every_process_of(uid) -> None:
    """Kill whatever the engine's user still runs, also what left its session."""
    if uid is None:
        return
    for _ in range(50):
        child = os.fork()
        if child == 0:
            try:
                os.setgid(uid)
                os.setuid(uid)
                os.kill(-1, signal.SIGKILL)  # every process this uid may signal
            except OSError:
                pass
            finally:
                os._exit(0)
        os.waitpid(child, 0)
        if not _runs_as(uid):
            return
        time.sleep(0.1)
    raise OSError("the engine's processes could not be ended")


def _runs_as(uid: int) -> bool:
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit():
            continue
        try:
            state = Path(entry.path, "stat").read_text().rpartition(")")[2].split()[0]
            if entry.stat().st_uid == uid and state not in "ZX":
                return True
        except OSError:
            continue
    return False


def run_engine(engine: Path, base: Path, job: dict, uid, beat, wanted) -> dict:
    """Run the engine; ``{returncode, stdout, stderr, timed_out}``.

    It is ended when *wanted* says that the host took the job back.
    """
    project = base / PROJECT
    outputs = {}
    # The preview's own limit ends it in words; this one is the last resort.
    limit = job["timeout"] + (45 if job["kind"] == CONTENT else 0)
    with open(base / "stdout", "wb+") as out, open(base / "stderr", "wb+") as err:
        process = subprocess.Popen(
            engine_command(engine, base, job),
            cwd=project,
            env=engine_environment(engine, project, job),
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            close_fds=True,
            preexec_fn=_become_engine(uid),
        )
        deadline = time.monotonic() + limit
        while process.poll() is None and time.monotonic() < deadline and wanted():
            beat()
            time.sleep(POLL_SECONDS)
        timed_out = process.returncode is None
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        end_every_process_of(uid)
        process.wait()
        for name, handle in (("stdout", out), ("stderr", err)):
            size = os.fstat(handle.fileno()).st_size
            handle.seek(max(0, size - OUTPUT_BYTES))
            text = handle.read(OUTPUT_BYTES).decode("utf-8", "replace")
            # The reader knows the files by their place in the project.
            outputs[name] = text.replace(f"{project}/", "").replace(str(project), ".")
    return {"returncode": process.returncode, "timed_out": timed_out, **outputs}


def give_back(made: Path, before: dict, target: Path, beat) -> tuple:
    """Copy the files the engine made or changed to *target*.

    ``([{path, sha256}], note)``. The engine has ended, but what it left is
    still its word: only regular files, opened without following a link, within
    the limits; anything else is left out and said.
    """
    given, total, note = [], 0, ""
    too_deep: list = []
    for relative, info in regular_files(made, too_deep):
        beat()
        name = relative.as_posix()
        if before.get(name) == _state(info):
            continue
        if len(given) >= MAX_FILES or total + info.st_size > MAX_BYTES:
            note = "The compile made more files than are given back."
            break
        destination = target / relative
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            sha256 = copied(made / relative, destination)
        except (OSError, ValueError):
            note = "Some files the compile made could not be read."
            continue
        total += info.st_size
        given.append({"path": name, "sha256": sha256})
    if too_deep and not note:
        note = f"Folders more than {MAX_DEPTH} deep are not given back."
    return given, note


def _state(info) -> tuple:
    return info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _prepare(folder: Path, base: Path, uid, beat) -> dict:
    """The engine's own copy of the job; the state of its project's files."""

    def copy():
        for name in (PROJECT, SNIPPET):
            if (folder / name).is_dir():
                shutil.copytree(folder / name, base / name, symlinks=True)
            else:
                (base / name).mkdir()
        (base / PROJECT / "logs").mkdir(exist_ok=True)
        for name in ("home", "tmp", MADE):
            (base / name).mkdir()

    if uid is None:
        copy()
    else:
        # By a child of that uid: the worker has no right to change an owner.
        os.chmod(base, 0o1777)
        child = os.fork()
        if child == 0:
            code = 1
            try:
                _become_engine(uid)()
                copy()
                code = 0
            finally:
                os._exit(code)
        while True:
            ended, status = os.waitpid(child, os.WNOHANG)
            if ended:
                break
            beat()
            time.sleep(POLL_SECONDS)
        if os.waitstatus_to_exitcode(status) != 0:
            raise OSError("the project could not be copied")
    return {
        relative.as_posix(): _state(info)
        for relative, info in regular_files(base / PROJECT)
    }


def _open_up(base: Path, uid) -> None:
    """Let the worker read what the engine wrote for itself alone.

    The worker has no right to read another user's private files, so a child of
    that user opens them; no other process of that user is left to interfere.
    A file that is open already is not touched: it would count as changed.
    """

    def open_to_all(path, wanted):
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode) or info.st_mode & wanted == wanted:
            return
        os.chmod(path, stat.S_IMODE(info.st_mode) | wanted)

    if uid is None:
        return
    child = os.fork()
    if child == 0:
        try:
            _become_engine(uid)()
            for name in (PROJECT, MADE):
                open_to_all(base / name, 0o755)
                for folder, names, files in os.walk(base / name):
                    for entry in names:  # before the walk enters them
                        open_to_all(os.path.join(folder, entry), 0o755)
                    for entry in files:
                        open_to_all(os.path.join(folder, entry), 0o644)
        except (OSError, RecursionError):
            pass  # what stays closed is left out, and said (give_back)
        finally:
            os._exit(0)
    os.waitpid(child, 0)


def _back_after(outbox: Path):
    """Seconds from the last sign of the life before to this start, else None."""
    last = []
    for file in (READY, ALIVE):
        try:
            last.append(float(json.loads((outbox / file).read_text("utf-8"))["at"]))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return round(max(0.0, time.time() - max(last)), 1) if last else None


def _empty(outbox: Path) -> None:
    """Remove the last life's answers."""
    for left in outbox.iterdir():
        if left.name == LIVES:
            continue
        if left.is_dir() and not left.is_symlink():
            shutil.rmtree(left)
        else:
            left.unlink()


def serve_one(slot: Path, engine: Path, work: Path, uid=ENGINE_ID, wait=None) -> bool:
    """Wait for one job, do it, answer. True when one was done."""
    inbox, outbox = slot / "in", slot / "out"
    # For the host: which worker waits longest, and how long the way back took.
    more = {"since": time.time(), "back_after": _back_after(outbox)}
    _empty(outbox)
    name = secrets.token_hex(16)
    folder = inbox / f"job-{name}"
    started = time.monotonic()
    beat = Beat(outbox, name, **more)
    while not folder.is_dir():
        beat(READY)
        if wait is not None and time.monotonic() - started > wait:
            return False
        time.sleep(POLL_SECONDS)
    beat = Beat(outbox, name, **more)
    beat()
    (outbox / READY).unlink(missing_ok=True)
    base = work / name
    base.mkdir(mode=0o755)
    try:
        job = checked_job(json.loads((folder / "job.json").read_text("utf-8")))
        before = _prepare(folder, base, uid, beat)
        answer = run_engine(engine, base, job, uid, beat, folder.is_dir)
        _open_up(base, uid)
        made, before = (
            (base / MADE, {}) if job["kind"] == CONTENT else (base / PROJECT, before)
        )
        files, note = give_back(made, before, outbox / f"files-{name}", beat)
        answer.update(files=files, note=note)
    except (OSError, ValueError, KeyError, RecursionError) as exc:
        end_every_process_of(uid)
        answer = {"error": f"{type(exc).__name__}: {exc}"[:500]}
    write_json(outbox / f"done-{name}.json", answer)
    # The next start empties ``out``: stay until the host has taken the answer,
    # which it says by removing the job. The engine has ended long before.
    answered = time.monotonic()
    while folder.is_dir() and time.monotonic() - answered < PICKUP_SECONDS:
        beat()
        time.sleep(POLL_SECONDS)
    return True


def rest_of_this_life(outbox: Path, lived: float) -> float:
    """Seconds to wait before ending, so that the next start is not delayed."""
    path = outbox / LIVES
    if lived >= MIN_LIFE_SECONDS:
        path.unlink(missing_ok=True)
        return 0.0
    try:
        short = int(json.loads(path.read_text("utf-8"))["short"])
    except (OSError, ValueError, KeyError, TypeError):
        short = 0
    if short < SHORT_LIVES:
        write_json(path, {"short": short + 1})
        return 0.0
    path.unlink(missing_ok=True)
    return MIN_LIFE_SECONDS - lived


def installed_engine() -> Path:
    """The folder of ``compile.sh``: the package, or the root of a checkout."""
    package = Path(__file__).resolve().parents[1]
    for folder in (package, package.parents[1]):
        if (folder / "compile.sh").is_file():
            return folder
    raise FileNotFoundError(f"no compile.sh beside {package}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--slot", type=Path, default=Path("/slot"))
    parser.add_argument("--work", type=Path, default=Path("/tmp"))
    parser.add_argument("--engine", type=Path, default=None)
    args = parser.parse_args(argv)
    if os.geteuid() != 0:
        parser.error("must be uid 0, to run the engine as another user")
    # `docker stop` ends it at once: PID 1 passes the signal on.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    started = time.monotonic()
    serve_one(args.slot, args.engine or installed_engine(), args.work)
    time.sleep(rest_of_this_life(args.slot / "out", time.monotonic() - started))
    return 0  # the container ends here, and its runtime starts a new one


if __name__ == "__main__":
    sys.exit(main())

# EOF
