#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_slot_content.py

"""One piece of LaTeX, compiled inside a slot by the function everyone uses.

The worker (``_slot_worker``) starts this as the engine's user. The job's
folder holds ``content/body.tex``, ``content/figures/`` and the project's TeX
files; :func:`~scitex_writer._compile.content.compile_content` does here what
it does on a person's own machine, and its files and answer go to ``made/``.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

#: The document's name inside the slot; the host gives its files their name.
NAME = "content"
RESULT = "result.json"
#: Files of a build the host may ask for, by suffix.
SUFFIXES = (".tex", ".pdf", ".log", ".aux", ".synctex.gz")


def compile_in(base: Path, options: dict) -> dict:
    """Compile the job in *base*; the answer that went to ``made/result.json``."""
    from .content import compile_content

    snippet, made = base / "content", base / "made"
    pictures = snippet / "figures"
    figures = (
        {path.name: path.read_bytes() for path in sorted(pictures.iterdir())}
        if pictures.is_dir()
        else None
    )
    result = compile_content(
        (snippet / "body.tex").read_text(encoding="utf-8"),
        project_dir=str(base / "project") if options["in_project"] else None,
        color_mode=options["color_mode"],
        name=NAME,
        timeout=int(options["timeout"]),
        keep_aux=options["keep_aux"],
        document=options["document"],
        latex_program=options["latex_program"],
        figures=figures,
    )
    if result.temp_dir:
        for suffix in SUFFIXES:
            built = Path(result.temp_dir) / f"{NAME}{suffix}"
            if built.is_file():
                shutil.copyfile(built, made / built.name)
    answer = {
        "success": bool(result.success),
        "exit_code": int(result.exit_code),
        "stdout": result.stdout,
        "stderr": result.stderr,
        "message": result.message or "",
    }
    (made / RESULT).write_text(json.dumps(answer), encoding="utf-8")
    return answer


def main(argv=None) -> int:
    base, options = sys.argv[1:] if argv is None else argv
    compile_in(Path(base), json.loads(options))
    return 0  # what LaTeX said is in the answer


__all__ = ["NAME", "RESULT", "SUFFIXES", "compile_in", "main"]

# EOF
