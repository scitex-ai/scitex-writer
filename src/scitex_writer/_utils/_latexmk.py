#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_latexmk.py

r"""The ONE LaTeX compile backend used by the diff pipeline: ``latexmk``.

``process_diff.sh`` picked between ``tectonic``, ``latexmk`` and a hand-rolled
3-pass ``pdflatex`` loop via ``SCITEX_WRITER_SELECTED_ENGINE``, and an unknown
value fell back to ``latexmk`` with a warning. The diff document is a derived
artifact, not the manuscript: it needs one reliable engine, not three. This
module keeps ``latexmk`` (the shell's default and the only rung installed by
``scitex-writer``'s own container recipe).

WHERE latexmk COMES FROM follows the main document's backend selection
(``get_cmd_latexmk`` in ``scripts/shell/modules/command_switching.src``):

1. native ``latexmk`` on ``PATH``;
2. the pinned TeX Live container -- ``apptainer``/``singularity`` running
   ``texlive.sif``, resolved exactly as ``container_runtime.src`` resolves it
   (``SCITEX_WRITER_TEXLIVE_APPTAINER_SIF`` when it names an existing file, else
   ``~/.scitex/writer/containers/texlive.sif``), with the enclosing git work tree
   bound so symlinked project media resolve inside the container.

The diff used to require rung 1 only. On a host whose main compile ran in the
container, the manuscript compiled and the diff failed with "latexmk not found"
(measured 2026-12-03: no host TeX, ``texlive.sif`` installed). The shell's HPC
``module load texlive`` rung has no Python equivalent; a loaded module puts
``latexmk`` on ``PATH``, which rung 1 already covers.

The flags are the shell's ``compile_with_latexmk``: ``-pdf -bibtex -synctex=1
-interaction=nonstopmode -file-line-error -output-directory=<log_dir> -gg``, with
``BIBINPUTS`` pointed at the project root so ``bibtex`` -- which latexmk runs from
the output directory -- still finds the bibliography.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Mapping, Optional

from .._utils._git_run import run_git
from .._compile._confine import (
    LATEXMK_CONFINED_FLAGS,
    NO_SHELL_ESCAPE_FLAG,
    engine_base_env,
)

DEFAULT_TIMEOUT_SEC = 120
"""The shell's ``SCITEX_WRITER_DIFF_TIMEOUT`` default: latexdiff output can send
latexmk into an endless rerun loop, so the diff compile is always bounded."""

TEXLIVE_SIF_ENV = "SCITEX_WRITER_TEXLIVE_APPTAINER_SIF"
"""The env var the shell's ``setup_latex_container`` honours first."""

CONTAINER_RUNTIMES = ("apptainer", "singularity")
"""Container runtimes in the shell's ``get_container_runtime`` order."""


class LatexmkUnavailableError(RuntimeError):
    """Raised when no latexmk backend exists (fail loud, never no-op)."""


class LatexmkFailedError(RuntimeError):
    """Raised when ``latexmk`` ran but produced no PDF (or timed out)."""


def texlive_sif(
    environ: Optional[Mapping[str, str]] = None, home: Optional[Path] = None
) -> Optional[Path]:
    """The installed TeX Live image, or ``None`` -- never pulls one.

    Mirrors ``_writer_resolve_sif texlive``: an env override that names an
    existing file wins, then the per-package canonical path.
    """
    env = os.environ if environ is None else environ
    override = env.get(TEXLIVE_SIF_ENV)
    if override and Path(override).is_file():
        return Path(override)
    base = Path.home() if home is None else Path(home)
    canonical = base / ".scitex" / "writer" / "containers" / "texlive.sif"
    return canonical if canonical.is_file() else None


def container_bind_dir(work_dir: Path) -> Path:
    """The enclosing git work tree of ``work_dir``, else ``work_dir`` itself.

    Same rule as the shell's ``container_bind_dir``: project media are symlinks
    into the producing repo, so binding only the project left them dangling
    inside the container (issue #535).
    """
    proc = run_git(
        ["rev-parse", "--show-toplevel"],
        work_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    top = proc.stdout.strip()
    if proc.returncode == 0 and top and Path(top).is_dir():
        return Path(top).resolve()
    return Path(work_dir).resolve()


def resolve_latexmk_command(
    work_dir: Path,
    extra_binds: tuple = (),
    environ: Optional[Mapping[str, str]] = None,
    home: Optional[Path] = None,
) -> list:
    """The argv prefix that runs ``latexmk``: native first, then the container.

    Parameters
    ----------
    work_dir : Path
        Directory latexmk runs in (the project root); it and its git work tree
        are bound into the container.
    extra_binds : tuple of Path
        Further directories the run writes to; bound when outside the work tree.
    environ, home :
        The environment and home directory to resolve against (default: the
        process's own). Injectable so the selection is testable on any host.

    Raises
    ------
    LatexmkUnavailableError
        Neither native latexmk nor a container runtime plus ``texlive.sif``.
    """
    env = os.environ if environ is None else environ
    search_path = env.get("PATH", "")
    native = shutil.which("latexmk", path=search_path)
    if native:
        return [native]

    runtime = next(
        (
            found
            for name in CONTAINER_RUNTIMES
            if (found := shutil.which(name, path=search_path))
        ),
        None,
    )
    sif = texlive_sif(env, home)
    if runtime and sif:
        work = Path(work_dir).resolve()
        bind = container_bind_dir(work)
        binds = [bind]
        for extra in extra_binds:
            extra = Path(extra).resolve()
            if not any(extra == b or b in extra.parents for b in binds):
                binds.append(extra)
        argv = [runtime, "exec"]
        for b in binds:
            argv += ["--bind", f"{b}:{b}"]
        return argv + ["--pwd", str(work), str(sif), "latexmk"]

    raise LatexmkUnavailableError(
        "latexmk not found on PATH, and no TeX Live container to run it in "
        f"(runtime: {runtime or 'no apptainer/singularity'}; image: "
        f"{sif or 'no texlive.sif'}). It is REQUIRED to compile the diff "
        "document. Fix: install TeX Live (Debian/Ubuntu: `apt-get install "
        "latexmk texlive-latex-extra`), or install apptainer and build the "
        "writer's TeX Live container with `scitex-writer containers install "
        f"texlive -y` (or set {TEXLIVE_SIF_ENV} to an existing .sif)."
    )


def require_latexmk(work_dir: Optional[Path] = None) -> list:
    """The latexmk argv prefix for ``work_dir`` (default: cwd), or raise."""
    return resolve_latexmk_command(Path(work_dir) if work_dir else Path.cwd())


def _main_argument(tex_file: Path, work_dir: Path) -> str:
    """How the main file is named to TeX: relative to the working directory.

    File access is confined to the working directory (see _compile/_confine),
    so a source inside it is named by its relative path; an absolute name would
    be refused. A source outside it keeps its absolute path and is refused.
    """
    resolved = tex_file.resolve()
    try:
        name = str(resolved.relative_to(Path(work_dir).resolve()))
        # A name that begins with a dash would be read as an option.
        return f"./{name}" if name.startswith("-") else name
    except ValueError:
        return str(resolved)


#: Same as in ``modules/engines/compile_latexmk.sh``.
_BIBTEX_READS_COPY = (
    '$bibtex = q{BIBINPUTS="$STXW_BIB_COPY:$BIBINPUTS" bibtex %O %S};'
)


def asks_for_xelatex(tex_file: Path) -> bool:
    """True when the document holds the line ``% !TeX program = xelatex``.

    The flattener writes it for Japanese, Chinese or Korean letters, and
    latexdiff keeps it (``modules/latex_program.src`` is the same rule).
    """
    text = Path(tex_file).read_text(encoding="utf-8", errors="replace")
    return bool(re.search(r"(?mi)^%+ *!TeX +program *= *xelatex", text))


def compile_tex(
    tex_file: Path,
    output_dir: Path,
    project_root: Optional[Path] = None,
    timeout_sec: int = DEFAULT_TIMEOUT_SEC,
) -> Path:
    """Compile ``tex_file`` with latexmk into ``output_dir``; return the PDF path.

    Raises :class:`LatexmkUnavailableError` when no latexmk backend exists, and
    :class:`LatexmkFailedError` on a non-zero exit, a timeout, or a run that
    reported success yet produced no PDF. The caller is responsible for moving the
    PDF out of ``output_dir`` -- this function never touches anything outside it.
    """
    from .._compile._turned_off import require_engine_allowed

    require_engine_allowed()
    work_dir = Path(project_root) if project_root else Path(tex_file).parent
    if not tex_file.is_file():
        raise LatexmkFailedError(f"TeX source not found: {tex_file}")
    output_dir.mkdir(parents=True, exist_ok=True)
    prefix = resolve_latexmk_command(
        work_dir, extra_binds=(Path(tex_file).parent, output_dir)
    )

    if asks_for_xelatex(tex_file):
        program = ["-pdfxe", f"-pdfxelatex=xelatex {NO_SHELL_ESCAPE_FLAG} %O %S"]
    else:
        program = ["-pdf", f"-pdflatex=pdflatex {NO_SHELL_ESCAPE_FLAG} %O %S"]

    env = engine_base_env()
    if project_root is not None:
        env["BIBINPUTS"] = f"{Path(project_root).resolve()}:"
        # The copy of the bibliography a merge made for BibTeX; latexmk puts the
        # working folder before BIBINPUTS, hence in the call of bibtex itself.
        copy = Path(project_root).resolve() / "00_shared/made_by_compile"
        if copy.is_dir():
            env["STXW_BIB_COPY"] = str(copy)
            program += ["-e", _BIBTEX_READS_COPY]

    command = [
        *prefix,
        *LATEXMK_CONFINED_FLAGS,
        *program,
        "-bibtex",
        "-synctex=1",
        "-interaction=nonstopmode",
        "-file-line-error",
        f"-output-directory={output_dir.resolve()}",
        "-gg",
        _main_argument(Path(tex_file), work_dir),
    ]
    try:
        proc = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            cwd=str(work_dir),
            env=env,
            timeout=timeout_sec,
        )
    except subprocess.TimeoutExpired as exc:
        raise LatexmkFailedError(
            f"latexmk timed out after {timeout_sec}s on {tex_file.name}. "
            "latexdiff markup can drive latexmk into an endless rerun loop. "
            "Raise the bound with diff(..., timeout_sec=300)."
        ) from exc

    pdf_file = output_dir / f"{tex_file.stem}.pdf"
    if proc.returncode != 0:
        tail = "\n".join((proc.stdout or "").splitlines()[-20:])
        raise LatexmkFailedError(
            f"latexmk exited {proc.returncode} on {tex_file.name}. Last output:\n{tail}"
        )
    if not pdf_file.is_file():
        raise LatexmkFailedError(
            f"latexmk reported success but wrote no PDF at {pdf_file}."
        )
    return pdf_file


__all__ = [
    "CONTAINER_RUNTIMES",
    "DEFAULT_TIMEOUT_SEC",
    "LatexmkFailedError",
    "LatexmkUnavailableError",
    "TEXLIVE_SIF_ENV",
    "asks_for_xelatex",
    "compile_tex",
    "container_bind_dir",
    "require_latexmk",
    "resolve_latexmk_command",
    "texlive_sif",
]

# EOF
