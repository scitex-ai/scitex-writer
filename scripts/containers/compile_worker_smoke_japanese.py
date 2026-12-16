#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: scripts/containers/compile_worker_smoke_japanese.py

"""Compile tiny Japanese documents through the REAL compile worker.

Two documents, one per TeX program a worker job may run:

* ``pdflatex`` (``latexmk -pdf``, the default): ``CJKutf8`` and the Wadalab
  ``min`` font (Debian/Ubuntu ``latex-cjk-common``,
  ``latex-cjk-japanese-wadalab``).
* ``xelatex`` (``latexmk -pdfxe``, a job's ``program: xelatex``, used by the
  article layouts in ``scitex-article.cls``): fontspec with the Noto CJK JP
  families the layout profiles name, and XeTeX's own Japanese line breaking
  (``texlive-xetex``, ``fonts-noto-cjk``). Bold faces are used too, as the
  layouts set headings in bold sans.

Each document is staged in a throwaway spool with the worker's own ``submit``
and compiled by the worker's own ``run_worker(once=True)``, with the worker's
command line, environment and limits. A worker that does not yet honour a
job's ``program`` (no ``PROGRAM_MODES``) cannot be asked for XeLaTeX; the
XeLaTeX document then runs with the same confined latexmk flags and TeX
environment the worker uses, in ``-pdfxe`` mode.

The script exits non-zero, printing the TeX log tail, unless every document
compiles to one page. Dockerfile.compile-worker runs it at build time, so an
image that cannot compile Japanese is never built::

    python3 -I compile_worker_smoke_japanese.py /opt/scitex-writer/_rest/_pool.py

tests/scitex_writer/_rest/test__pool.py compiles the same sources through the
worker on a machine whose TeX has the packages.
"""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCES = {
    "pdflatex": (
        "\\documentclass{article}\n"
        "\\usepackage{CJKutf8}\n"
        "\\begin{document}\n"
        "\\begin{CJK}{UTF8}{min}日本語のテスト\\end{CJK}\n"
        "\\end{document}\n"
    ).encode("utf-8"),
    "xelatex": (
        "\\documentclass{article}\n"
        "\\usepackage{fontspec}\n"
        "\\setmainfont{Noto Serif CJK JP}\n"
        "\\setsansfont{Noto Sans CJK JP}\n"
        '\\XeTeXlinebreaklocale "ja"\n'
        "\\begin{document}\n"
        "日本語のテスト。{\\bfseries 太字}と{\\sffamily\\bfseries 見出し}。\n"
        "\\end{document}\n"
    ).encode("utf-8"),
}
#: Kept for callers that want the pdfLaTeX document alone.
SOURCE = SOURCES["pdflatex"]
_OUTPUT_RE = re.compile(r"Output written on .*?\((\d+) pages?")
_MISSING_FONT_RE = re.compile(r"font .* (cannot be found|not loadable)", re.I)


def load_pool(path: Path):
    spec = importlib.util.spec_from_file_location("_stxw_pool_smoke", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _record(pool, program: str) -> dict:
    now = pool.iso(pool.utcnow())
    record = {
        "id": f"japanese-smoke-{program}-0000",
        "owner": "smoke",
        "pool": "public",
        "priority_class": "public",
        "state": "queued",
        "main": "main.tex",
        "created_at": now,
        "updated_at": now,
        "wall_seconds": 120.0,
        "max_pages": 5,
        "max_pdf_bytes": 20_000_000,
    }
    if program != "pdflatex":
        record["program"] = program
    return record


def _through_worker(pool, program: str, source: bytes) -> dict:
    record = _record(pool, program)
    with tempfile.TemporaryDirectory(prefix="stxw-ja-smoke-") as spool:
        pool.submit(Path(spool), "public", record, [("main.tex", source)])
        pool.run_worker(spool, "public", once=True)
        done = Path(spool) / "public" / "done" / record["id"]
        job = pool.read_json(done / "job.json")
        log = done / "log.txt"
        job["log_tail"] = log.read_text(errors="replace") if log.is_file() else ""
    return job


def _confined_xelatex(pool, source: bytes) -> dict:
    """XeLaTeX with the worker's confined flags and env, for an older worker."""
    with tempfile.TemporaryDirectory(prefix="stxw-ja-smoke-") as work:
        workdir = Path(work)
        (workdir / "src").mkdir()
        (workdir / "src" / "main.tex").write_bytes(source)
        command = [
            "-pdfxe" if arg == "-pdf" else arg
            for arg in pool.latexmk_command("main.tex")
        ]
        proc = subprocess.run(
            command,
            cwd=workdir / "src",
            env=pool.tex_env(workdir),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=300,
        )
        log = workdir / "src" / "main.log"
        text = log.read_text(errors="replace") if log.is_file() else ""
        pages = _OUTPUT_RE.search(text)
        ok = proc.returncode == 0 and (workdir / "src" / "main.pdf").is_file()
        return {
            "state": "succeeded" if ok else "failed",
            "result": {"pages": int(pages.group(1))} if ok and pages else None,
            "error": None if ok else {"returncode": proc.returncode},
            "log_tail": text[-4096:],
        }


def compile_japanese(pool_file: Path, program: str = "pdflatex") -> dict:
    """The finished job record of one Japanese compile with ``program``."""
    pool = load_pool(pool_file)
    source = SOURCES[program]
    if program == "pdflatex" or program in getattr(pool, "PROGRAM_MODES", {}):
        return _through_worker(pool, program, source)
    return _confined_xelatex(pool, source)


def failure(job: dict) -> str | None:
    """Why ``job`` is not a clean one-page compile, or None."""
    pages = (job.get("result") or {}).get("pages")
    if (job.get("state"), pages) != ("succeeded", 1):
        return f"state={job.get('state')} pages={pages} error={json.dumps(job.get('error'))}"
    if _MISSING_FONT_RE.search(job.get("log_tail", "")):
        return "a font was missing (see the log)"
    return None


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(f"usage: {argv[0]} <path to _pool.py>", file=sys.stderr)
        return 2
    failed = 0
    for program in SOURCES:
        job = compile_japanese(Path(argv[1]), program)
        why = failure(job)
        if why is None:
            print(
                f"OK: the worker compiled a Japanese document with {program} (1 page)"
            )
            continue
        failed += 1
        print(job.get("log_tail", ""), file=sys.stderr)
        print(f"FAIL: {program}: {why}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

# EOF
