#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: scripts/containers/compile_worker_smoke_japanese.py

"""Compile a tiny Japanese document through the REAL compile worker.

The worker runs ``latexmk -pdf`` (pdfLaTeX) and nothing else, so a Japanese
manuscript compiles there with the ``CJKutf8`` package and a Japanese Type 1
font: ``latex-cjk-common`` and ``latex-cjk-japanese-wadalab`` on Debian/Ubuntu
(the ``min`` and ``goth`` families).

This script stages one job in a throwaway spool with the worker's own
``submit`` and lets the worker's own ``run_worker(once=True)`` compile it, with
the worker's command line, environment and limits. It exits non-zero, printing
the TeX log tail, unless the job succeeds with one page.

Dockerfile.compile-worker runs it at build time, so an image that cannot
compile Japanese is never built::

    python3 -I compile_worker_smoke_japanese.py /opt/scitex-writer/_rest/_pool.py

tests/scitex_writer/_rest/test__pool.py runs it on a machine whose TeX has the
packages.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
from pathlib import Path

SOURCE = (
    "\\documentclass{article}\n"
    "\\usepackage{CJKutf8}\n"
    "\\begin{document}\n"
    "\\begin{CJK}{UTF8}{min}日本語のテスト\\end{CJK}\n"
    "\\end{document}\n"
).encode("utf-8")


def load_pool(path: Path):
    spec = importlib.util.spec_from_file_location("_stxw_pool_smoke", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def compile_japanese(pool_file: Path) -> dict:
    """The finished job record of one Japanese compile by the worker."""
    pool = load_pool(pool_file)
    now = pool.iso(pool.utcnow())
    record = {
        "id": "japanese-smoke-000000",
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
    with tempfile.TemporaryDirectory(prefix="stxw-ja-smoke-") as spool:
        pool.submit(Path(spool), "public", record, [("main.tex", SOURCE)])
        pool.run_worker(spool, "public", once=True)
        done = Path(spool) / "public" / "done" / record["id"]
        job = pool.read_json(done / "job.json")
        log = done / "log.txt"
        job["log_tail"] = log.read_text(errors="replace") if log.is_file() else ""
    return job


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(f"usage: {argv[0]} <path to _pool.py>", file=sys.stderr)
        return 2
    job = compile_japanese(Path(argv[1]))
    pages = (job.get("result") or {}).get("pages")
    if (job.get("state"), pages) != ("succeeded", 1):
        print(json.dumps(job.get("error"), indent=2), file=sys.stderr)
        print(job["log_tail"], file=sys.stderr)
        print("FAIL: the worker did not compile the Japanese document", file=sys.stderr)
        return 1
    print("OK: the worker compiled a Japanese document (CJKutf8, pdfLaTeX, 1 page)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

# EOF
