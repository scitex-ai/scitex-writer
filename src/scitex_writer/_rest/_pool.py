#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_rest/_pool.py

"""The out-of-process compile pool: spool layout, job records, and the worker.

The web process never runs TeX. ``writer.compiles.create`` validates a source
bundle and drops it into a SPOOL directory shared with a separate worker; the
worker (``scitex-writer api serve-compiles``) claims jobs by atomic rename,
compiles each in a fresh temp dir under resource limits, and writes the
result back. The web process reads job state from the same spool.

STDLIB ONLY, on purpose: the sandbox image needs TeX Live and a Python 3.10+
interpreter, nothing else, and can run this file directly::

    python3 _pool.py --spool /spool --pool public

Spool layout (one tree per pool, ``public`` or ``member``)::

    <spool>/<pool>/tmp/<id>/        staging (written, then renamed into queued/)
    <spool>/<pool>/queued/<id>/     job.json + src/<bundle files>
    <spool>/<pool>/running/<id>/    claimed by one worker (atomic rename)
    <spool>/<pool>/done/<id>/       job.json + output.pdf + log.txt (24 h)
    <spool>/<pool>/worker-<name>.heartbeat   touched every 5 s

Intended sandbox container (hub compose; infra, not this package)::

    docker run --network none --read-only --tmpfs /tmp \\
        --security-opt no-new-privileges --cap-drop ALL --user 1000:1000 \\
        --pids-limit 256 --memory 2g --cpus 2 \\
        -v <spool>:/spool <texlive-image> \\
        scitex-writer api serve-compiles --spool /spool --pool public

Two such worker processes serve the public pool. Only ``/spool`` and the
tmpfs ``/tmp`` are writable; the worker needs no network and no privilege.
See ``docs/05_DESIGN_PUBLIC_COMPILE_POOL.md``.
"""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path


def _load_beside(name: str):
    """A module of ``_compile``: ``_confine`` (how TeX is run) or ``_turned_off``.

    The worker is started as a FILE under ``python -I`` (no package on its
    path), so the module is loaded from its place beside this one. Both import
    the standard library only.
    """
    if __package__:
        return importlib.import_module(f".._compile.{name}", __package__)
    path = Path(__file__).resolve().parent.parent / "_compile" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_stxw{name}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_confine = _load_beside("_confine")
_turned_off = _load_beside("_turned_off")

POOLS = ("public", "member")
#: Worker pick order (API-Q003): paid before member before public, then age.
PRIORITY_RANK = {"paid": 0, "member": 1, "public": 2}
STATES = ("queued", "running", "succeeded", "failed", "canceled")
HEARTBEAT_SECONDS = 5.0
HEARTBEAT_FRESH_SECONDS = 30.0
RETENTION_SECONDS = 24 * 3600
LOG_TAIL_BYTES = 4096
#: Per-process limits applied in the TeX child (preexec_fn).
RLIMIT_AS_BYTES = 2 * 1024**3
RLIMIT_CPU_SECONDS = 240
#: The kernel stops a program with SIGXCPU at the limit, and with SIGKILL only
#: this much later: SIGKILL alone could also come from the memory limit of the
#: container, SIGXCPU comes from nothing but the processor-time limit.
RLIMIT_CPU_GRACE_SECONDS = 5
RLIMIT_FSIZE_BYTES = 64 * 1024**2
JOB_ID_RE = re.compile(r"^[A-Za-z0-9_-]{20,64}$")
_OUTPUT_RE = re.compile(r"Output written on .*?\((\d+) pages?, (\d+) bytes\)")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


# --------------------------------------------------------------------- spool


def _chown_tree(top: Path, owner) -> None:
    """Give ``top`` and everything under it to ``owner`` (uid, gid)."""
    for path in (top, *top.rglob("*")):
        os.lchown(path, *owner)


def pool_dir(spool: Path, pool: str, owner=None) -> Path:
    """The pool's directory tree; with ``owner`` (uid, gid), handed to it."""
    if pool not in POOLS:
        raise ValueError(f"unknown pool {pool!r}")
    root = Path(spool) / pool
    for sub in ("tmp", "queued", "running", "done"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    if owner is not None:
        for path in (root, *(root / s for s in ("tmp", "queued", "running", "done"))):
            os.lchown(path, *owner)
    return root


def write_json(path: Path, data: dict) -> None:
    """Atomic: a reader sees the old or the new record, never half of one."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def find_job(spool: Path, job_id: str) -> tuple[Path, dict] | None:
    """``(job_dir, record)`` for ``job_id`` in any pool and stage, else None."""
    if not JOB_ID_RE.match(job_id or ""):
        return None
    for pool in POOLS:
        for stage in ("done", "running", "queued"):
            job_dir = Path(spool) / pool / stage / job_id
            record = read_json(job_dir / "job.json")
            if record is not None:
                return job_dir, record
    return None


def finished_records(spool: Path, job_id: str = "") -> list[dict]:
    """The records of the finished jobs of every pool, or of ``job_id`` only."""
    if job_id and not JOB_ID_RE.fullmatch(job_id):
        return []
    out = []
    for pool in POOLS:
        done = Path(spool) / pool / "done"
        folders = [done / job_id] if job_id else sorted(done.glob("*"))
        # None: no such job, or the janitor removed it meanwhile.
        records = (read_json(folder / "job.json") for folder in folders)
        out += [record for record in records if record is not None]
    return out


def queued_records(spool: Path, pool: str) -> list[dict]:
    """Queued jobs of ``pool`` in pick order (class, then age)."""
    out = []
    root = Path(spool) / pool / "queued"
    if not root.is_dir():
        return out
    for job_dir in root.iterdir():
        record = read_json(job_dir / "job.json")
        if record is not None:
            out.append(record)
    out.sort(
        key=lambda r: (PRIORITY_RANK.get(r.get("priority_class"), 9), r["created_at"])
    )
    return out


def fresh_worker(spool: Path, pool: str, now: float | None = None) -> bool:
    """Whether a worker of ``pool`` heartbeat in the last 30 s."""
    now = time.time() if now is None else now
    root = Path(spool) / pool
    if not root.is_dir():
        return False
    for beat in root.glob("worker-*.heartbeat"):
        try:
            if now - beat.stat().st_mtime < HEARTBEAT_FRESH_SECONDS:
                return True
        except OSError:
            continue
    return False


def submit(spool: Path, pool: str, record: dict, files: list, owner=None) -> Path:
    """Stage ``files`` (validated ``(path, bytes)``) and enqueue atomically.

    With ``owner`` (uid, gid) the staged job is handed to it BEFORE the rename,
    so a worker of that uid finds every queued job already its own.
    """
    root = pool_dir(spool, pool, owner)
    staging = root / "tmp" / record["id"]
    src = staging / "src"
    src.mkdir(parents=True)
    for rel, data in files:
        target = src.joinpath(*rel.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(target, flags, 0o644)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
    write_json(staging / "job.json", record)
    if owner is not None:
        _chown_tree(staging, owner)
    queued = root / "queued" / record["id"]
    os.rename(staging, queued)
    return queued


# -------------------------------------------------------------------- worker


def _limits(cpu: int):
    def apply():  # runs in the child between fork and exec
        import resource

        os.setsid()
        resource.setrlimit(resource.RLIMIT_AS, (RLIMIT_AS_BYTES, RLIMIT_AS_BYTES))
        hard = cpu + RLIMIT_CPU_GRACE_SECONDS
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, hard))
        resource.setrlimit(
            resource.RLIMIT_FSIZE, (RLIMIT_FSIZE_BYTES, RLIMIT_FSIZE_BYTES)
        )
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    return apply


def tex_env(workdir: Path) -> dict:
    """A minimal environment: no inherited secrets, paranoid TeX file access."""
    return _confine.tex_env(workdir)


#: latexmk mode per TeX program a job may ask for (default pdflatex).
PROGRAM_MODES = {"pdflatex": "-pdf", "xelatex": "-pdfxe"}


def latexmk_command(main: str, program: str = "pdflatex") -> list:
    return [
        "latexmk",
        *_confine.LATEXMK_CONFINED_FLAGS,
        PROGRAM_MODES[program],
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-file-line-error",
        "-cd",
        main,
    ]


def _problem(code: str, detail: str, **extra) -> dict:
    status = 422 if code != "writer.internal_error" else 500
    body = {
        "type": f"https://scitex.ai/problems/{code}",
        "title": code.rsplit(".", 1)[-1].replace("_", " ").capitalize(),
        "status": status,
        "detail": detail,
        "code": code,
        "retryable": False,
        "errors": [],
    }
    body.update(extra)
    return body


def _beat(heartbeat: Path) -> None:
    heartbeat.touch()
    os.utime(heartbeat, None)


def cpu_limit(job: dict) -> int:
    """The processor time each program of the job may use, in seconds."""
    return int(job.get("cpu_seconds", RLIMIT_CPU_SECONDS))


def _children_cpu_seconds() -> float:
    """Processor time of the ended children and of the programs below them."""
    import resource

    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    return used.ru_utime + used.ru_stime


def stopped_by_cpu_limit(code: int, output: str, used: float, limit: float) -> bool:
    """Whether the processor-time limit ended latexmk or a program below it.

    The limit stops TeX itself; latexmk lives on and ends with code 12, as it
    does for every mistake in the text. Two facts together tell them apart:

    * latexmk's last summary names the return code of the program it ran, and
      the shell between them makes 128 + SIGXCPU of the signal. Only this limit
      sends SIGXCPU (see ``RLIMIT_CPU_GRACE_SECONDS``).
    * the programs together used at least the limit. The kernel counts it, so a
      text that prints the same words is not believed.

    The time alone is no proof: many runs of a long paper add up to it.
    """
    if code == -signal.SIGXCPU:
        return True
    summary = output.rpartition("Collected error summary")[2]
    codes = re.findall(r"Command for '[^'\n]+' gave return code (\d+)", summary)
    return str(128 + signal.SIGXCPU) in codes and used >= limit


def duration(seconds: float) -> str:
    """A time limit in words: whole minutes as minutes."""
    minutes, rest = divmod(int(seconds), 60)
    number, unit = (int(seconds), "second") if rest else (minutes, "minute")
    return f"{number} {unit}" + ("" if number == 1 else "s")


def _run_tex(job: dict, workdir: Path, heartbeat: Path) -> tuple:
    """Run latexmk; ``(returncode, reason)`` with reason wall/cpu/None."""
    wall = float(job["wall_seconds"])
    cpu = cpu_limit(job)
    used_before = _children_cpu_seconds()
    with open(workdir / "latexmk.out", "wb") as out:
        proc = subprocess.Popen(
            latexmk_command(job["main"], job.get("program", "pdflatex")),
            cwd=workdir / "src",
            env=tex_env(workdir),
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            preexec_fn=_limits(cpu),
        )
        started = time.monotonic()
        last_beat = started
        while proc.poll() is None:
            now = time.monotonic()
            if now - started > wall:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
                return proc.returncode, "wall_seconds"
            if now - last_beat >= HEARTBEAT_SECONDS:
                _beat(heartbeat)
                last_beat = now
            time.sleep(0.1)
    output = (workdir / "latexmk.out").read_text(errors="replace")
    used = _children_cpu_seconds() - used_before
    if stopped_by_cpu_limit(proc.returncode, output, used, cpu):
        return proc.returncode, "cpu_seconds"
    return proc.returncode, None


def _log_tail(workdir: Path, main: str) -> str:
    log = workdir / "src" / (main[: -len(".tex")] + ".log")
    source = log if log.is_file() else workdir / "latexmk.out"
    try:
        data = source.read_bytes()
    except OSError:
        return ""
    return data[-LOG_TAIL_BYTES:].decode("utf-8", errors="replace")


def _pages(log_text: str) -> int | None:
    found = _OUTPUT_RE.findall(log_text)
    return int(found[-1][0]) if found else None


def compile_job(job_dir: Path, job: dict, heartbeat: Path) -> dict:
    """Compile the claimed job in a fresh temp dir; the finished record."""
    if _turned_off.switched_off():
        shutil.rmtree(job_dir / "src", ignore_errors=True)
        return _finish(
            job,
            error=_problem(
                "writer.compile_unavailable",
                _turned_off.TURNED_OFF_SENTENCE,
                status=503,
                retryable=True,
            ),
        )
    workdir = Path(tempfile.mkdtemp(prefix="stxw-compile-"))
    try:
        shutil.copytree(job_dir / "src", workdir / "src", symlinks=False)
        code, reason = _run_tex(job, workdir, heartbeat)
        main = job["main"]
        log_path = workdir / "src" / (main[: -len(".tex")] + ".log")
        full_log = log_path.read_text(errors="replace") if log_path.is_file() else ""
        tail = _log_tail(workdir, main)
        (job_dir / "log.txt").write_text(tail, encoding="utf-8")
        pdf = workdir / "src" / (main[: -len(".tex")] + ".pdf")
        if reason is not None:
            waited = reason == "wall_seconds"
            limit = job["wall_seconds"] if waited else cpu_limit(job)
            after = duration(limit) + ("" if waited else " of computing")
            return _finish(
                job,
                error=_problem(
                    "writer.time_limit_reached",
                    f"The PDF was not finished after {after}, so it was stopped. "
                    "Look for a command that never ends.",
                    limit=reason,
                    **{reason: limit},
                ),
            )
        if code != 0 or not pdf.is_file():
            return _finish(
                job,
                error=_problem(
                    "writer.compile_failed",
                    f"latexmk exited with status {code}; see log_tail",
                ),
            )
        pages, size = _pages(full_log), pdf.stat().st_size
        if pages is None:
            return _finish(
                job,
                error=_problem(
                    "writer.compile_failed", "the TeX log does not state a page count"
                ),
            )
        for limit, value, cap in (
            ("max_pages", pages, job["max_pages"]),
            ("max_pdf_bytes", size, job["max_pdf_bytes"]),
        ):
            if value > cap:
                return _finish(
                    job,
                    error=_problem(
                        "writer.limits_exceeded",
                        f"the PDF exceeds {limit} ({value} > {cap})",
                        limit=limit,
                        **{limit: cap},
                    ),
                )
        shutil.copyfile(pdf, job_dir / "output.pdf")
        return _finish(job, result={"pages": pages, "pdf_bytes": size})
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        shutil.rmtree(job_dir / "src", ignore_errors=True)


def _finish(job: dict, *, result: dict | None = None, error: dict | None = None):
    now = utcnow()
    job = dict(job)
    job.update(
        state="succeeded" if error is None else "failed",
        percent=100,
        message="compiled" if error is None else error["detail"],
        updated_at=iso(now),
        finished_at=iso(now),
        expires_at=iso(now + timedelta(seconds=RETENTION_SECONDS)),
        error=error,
    )
    if result is not None:
        job["result"] = {
            "compile_id": job["id"],
            "pages": result["pages"],
            "pdf_bytes": result["pdf_bytes"],
            "expires_at": job["expires_at"],
        }
    return job


def claim(root: Path) -> tuple[Path, dict] | None:
    """Claim the next queued job by atomic rename (one worker wins)."""
    for record in queued_records(root.parent, root.name):
        src = root / "queued" / record["id"]
        dst = root / "running" / record["id"]
        try:
            os.rename(src, dst)
        except OSError:
            continue  # another worker took it
        record.update(
            state="running",
            percent=10,
            message="compiling",
            updated_at=iso(utcnow()),
            started_at=iso(utcnow()),
        )
        write_json(dst / "job.json", record)
        return dst, record
    return None


def janitor(root: Path, now: datetime | None = None) -> int:
    """Delete finished jobs past expiry; fail jobs a dead worker left running."""
    now = now or utcnow()
    removed = 0
    for job_dir in list((root / "done").iterdir()):
        record = read_json(job_dir / "job.json")
        expires = record and record.get("expires_at")
        if not expires or parse_iso(expires) <= now:
            shutil.rmtree(job_dir, ignore_errors=True)
            removed += 1
    for job_dir in list((root / "running").iterdir()):
        record = read_json(job_dir / "job.json")
        if record is None:
            continue
        started = parse_iso(record.get("started_at") or record["created_at"])
        if (now - started).total_seconds() > 2 * float(record["wall_seconds"]) + 60:
            failed = _finish(
                record,
                error=_problem(
                    "writer.internal_error",
                    "the compile worker stopped during this job",
                ),
            )
            write_json(job_dir / "job.json", failed)
            shutil.rmtree(job_dir / "src", ignore_errors=True)
            os.rename(job_dir, root / "done" / job_dir.name)
    return removed


def process_one(root: Path, heartbeat: Path) -> bool:
    """Claim and compile one job; False when the queue is empty."""
    claimed = claim(root)
    if claimed is None:
        return False
    job_dir, record = claimed
    try:
        finished = compile_job(job_dir, record, heartbeat)
    except Exception as exc:  # noqa: BLE001 - a job never takes the worker down
        finished = _finish(
            record,
            error=_problem(
                "writer.internal_error",
                f"the compile worker failed: {type(exc).__name__}",
            ),
        )
    write_json(job_dir / "job.json", finished)
    os.rename(job_dir, root / "done" / job_dir.name)
    return True


def run_worker(spool, pool: str, *, once: bool = False, poll: float = 1.0) -> int:
    """The worker loop: heartbeat, janitor, claim, compile. Returns jobs done."""
    root = pool_dir(Path(spool), pool)
    heartbeat = root / f"worker-{socket.gethostname()}-{os.getpid()}.heartbeat"
    stop = {"now": False}

    def _stop(*_args):
        stop["now"] = True

    signal.signal(signal.SIGTERM, _stop)
    done = 0
    last_janitor = 0.0
    try:
        while not stop["now"]:
            _beat(heartbeat)
            if time.monotonic() - last_janitor > 60:
                janitor(root)
                last_janitor = time.monotonic()
            worked = process_one(root, heartbeat)
            done += int(worked)
            if once:
                break
            if not worked:
                time.sleep(poll)
    finally:
        heartbeat.unlink(missing_ok=True)
    return done


def build_parser() -> argparse.ArgumentParser:
    """The worker's command line (hosts check their container args against it)."""
    parser = argparse.ArgumentParser(
        prog="serve-compiles", description=__doc__.split("\n")[0]
    )
    parser.add_argument("--spool", required=True)
    parser.add_argument("--pool", choices=POOLS, default="public")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--poll-interval", type=float, default=1.0)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    run_worker(args.spool, args.pool, once=args.once, poll=args.poll_interval)
    return 0


if __name__ == "__main__":
    sys.exit(main())

# EOF
