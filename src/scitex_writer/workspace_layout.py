#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/workspace_layout.py

"""Where things live inside a writer project — the single source of truth.

A writer project has TWO roots and they are not the same directory::

    <project_dir>/                       the project root the user names
    <project_dir>/.scitex/writer/        the writer WORKSPACE

Everything the author owns — ``00_shared/``, ``01_manuscript/``, ``config/`` —
hangs off the WORKSPACE. The compile ENGINE (``compile.sh``, ``scripts/``) is not
in the project at all: it ships in the installed package (:func:`engine_root`). That one hidden segment is the whole content of this module,
and it exists because it was being re-typed.

WHY THIS MODULE EXISTS (measured 2026-08-17, prod). Full compilation was dead
for every user with::

    bash: /workspace/scripts/shell/compile_manuscript.sh: No such file or directory

The script was real; it was at ``/workspace/.scitex/writer/scripts/shell/``.
The caller had spelled the path out by hand because writer published nothing to
import — so writer's layout became a string literal in somebody else's
codebase, and drifted the moment it was written. Publishing the layout is the
fix; a second copy of the string anywhere is the bug.

So: **if you need a path inside a writer project, compose it from here.** Do
not join ``"scripts"`` and ``"shell"`` yourself, in this package or any other.
This module is public (no leading underscore) precisely so downstream packages
— scitex-hub among them — can import it instead of guessing.

NOTHING HERE GUESSES WHICH ROOT YOU HOLD. :func:`workspace_dir` always appends
the segment and :func:`compile_script_relpath` is always relative to the
workspace, so composing them twice by mistake produces an obviously wrong path
rather than a plausible one. An "accepts either root" helper was considered and
rejected: the scitex-writer repository is itself a workspace that ALSO contains
a ``.scitex/writer/`` directory, so no heuristic can tell the two roots apart
from the path alone, and one that appeared to would be wrong exactly where it
was trusted most.
"""

from __future__ import annotations

import os
import shlex
import sys
import warnings
from pathlib import Path
from typing import Optional, Union

from ._utils._safe_write import (  # noqa: F401 -- re-exported layout API
    _open_or_make_dir,
    _vendored_script_mode,
    _write_under,
    is_inside,
)

__all__ = [
    "WORKSPACE_RELPATH",
    "SHELL_SCRIPTS_RELPATH",
    "COMPILE_SCRIPT_RELPATHS",
    "ENGINE_RELPATHS",
    "ENGINE_ROOT_ENV",
    "LOG_RELPATH",
    "workspace_dir",
    "compile_script_relpath",
    "compile_script",
    "is_workspace",
    "resolve_workspace",
    "misplaced_files",
    "misplaced_notice",
    "NotAWriterWorkspaceError",
    "EngineNotFoundError",
    "engine_root",
    "engine_script",
    "engine_env",
    "package_scripts_dir",
    "vendored_engine_paths",
    "prune_vendored_engine",
    "is_inside",
]

PathLike = Union[str, Path]

WORKSPACE_RELPATH = Path(".scitex") / "writer"
"""The writer workspace, relative to the project root.

Mirrors what :func:`scitex_writer.ensure_workspace` creates. Hidden by the
dotfile convention, which is exactly why callers forget the segment exists.
"""

SHELL_SCRIPTS_RELPATH = Path("scripts") / "shell"
"""The compile scripts' directory, relative to the ENGINE root."""

COMPILE_SCRIPT_RELPATHS = {
    doc_type: SHELL_SCRIPTS_RELPATH / f"compile_{doc_type}.sh"
    for doc_type in ("manuscript", "supplementary", "revision")
}
"""doc_type -> compile script, relative to the ENGINE root.

Derived from one pattern rather than written out three times: three literal
entries are three chances to update two of them.
"""


def workspace_dir(project_dir: PathLike) -> Path:
    """The writer workspace inside a PROJECT ROOT.

    Always appends :data:`WORKSPACE_RELPATH`. Pass a project root; passing a
    workspace gives you a nested path that does not exist, which is the
    intended failure — see the module docstring on why this does not try to
    detect which root it was handed.

    Parameters
    ----------
    project_dir : str or pathlib.Path
        The project root.

    Returns
    -------
    pathlib.Path
        The workspace directory. Not created, and not required to exist.

    Examples
    --------
    >>> workspace_dir("/tmp/paper").as_posix()
    '/tmp/paper/.scitex/writer'
    """
    return Path(project_dir) / WORKSPACE_RELPATH


def compile_script_relpath(doc_type: str) -> Path:
    """The compile script for ``doc_type``, relative to the ENGINE root.

    The absolute path is :func:`engine_script`; it lives in the installed
    package, not the project.

    Parameters
    ----------
    doc_type : str
        One of ``manuscript``, ``supplementary``, ``revision``.

    Returns
    -------
    pathlib.Path
        e.g. ``scripts/shell/compile_manuscript.sh``.

    Raises
    ------
    ValueError
        If ``doc_type`` is not a known document type. Names the valid set,
        because the caller supplying a bad one cannot see this dict.

    Examples
    --------
    >>> compile_script_relpath("manuscript").as_posix()
    'scripts/shell/compile_manuscript.sh'
    """
    try:
        return COMPILE_SCRIPT_RELPATHS[doc_type]
    except KeyError:
        raise ValueError(
            f"unknown doc_type {doc_type!r}; "
            f"choose from {sorted(COMPILE_SCRIPT_RELPATHS)}"
        ) from None


def compile_script(project_root: PathLike, doc_type: str) -> Path:
    """DEPRECATED (2.49; removed in 2.51): the VENDORED compile script path.

    Returns ``<project_root>/.scitex/writer/scripts/shell/compile_<doc_type>.sh``
    exactly as before 2.49, so existing callers keep importing and keep
    resolving the copy an older workspace carries. A workspace created by
    2.49+ has no such copy: the engine runs from the installed package. Use
    :func:`engine_script` (the script) with :func:`engine_env` (which project
    it compiles), or ``scitex_writer.compile.manuscript(project_root)``.

    Raises
    ------
    ValueError
        If ``doc_type`` is not a known document type.
    """
    warnings.warn(
        "scitex_writer.workspace_layout.compile_script() is deprecated since "
        "2.49 and will be removed in 2.51: projects no longer carry the compile "
        "engine. Use engine_script(doc_type) with engine_env(workspace), or "
        "scitex_writer.compile.<doc_type>(project_root).",
        DeprecationWarning,
        stacklevel=2,
    )
    return workspace_dir(project_root) / compile_script_relpath(doc_type)


def is_workspace(path: PathLike) -> bool:
    """Heuristic: does ``path`` look like a writer WORKSPACE rather than a
    PROJECT ROOT?

    A workspace is the directory that directly contains ``00_shared/``, or
    whose path tail equals ``WORKSPACE_RELPATH`` (``.scitex/writer``). This is
    intentionally a *hint* for tolerance, not a root detector: the module
    docstring explains why no path-only rule can tell the two roots apart
    with certainty (this repo is itself a workspace that also contains a
    ``.scitex/writer``). Callers that must be exact should compare against
    :func:`workspace_dir` of the root they hold.
    """
    p = Path(path)
    if (p / "00_shared").is_dir():
        return True
    return (
        p.name == WORKSPACE_RELPATH.name and p.parent.name == WORKSPACE_RELPATH.parts[0]
    )


def resolve_workspace(project_dir: PathLike) -> Path:
    """Return the writer WORKSPACE for the project a caller named.

    The contract (scitex-hub leaf-v2 mount, 2026-09-14): the hub hands every
    leaf the PROJECT ROOT; the leaf owns root→workspace. This is the single
    entry the leaf uses to turn "whatever root-ish path I was given" into the
    workspace, tolerant of both spellings:

    * given a PROJECT ROOT  → return :func:`workspace_dir` of it;
    * given the WORKSPACE   → return it as is (has ``00_shared/``, or its tail
      is ``.scitex/writer``). A root whose ``00_shared/`` is only a left-over
      (see :func:`misplaced_files`) is still a root;
    * given a directory that is neither (no workspace, no ``00_shared/``) →
      raise :class:`NotAWriterWorkspaceError` naming BOTH the path given and
      the workspace that would be expected under it — never a bare
      ``FileNotFoundError`` downstream (the 2026-08/2026-09 defect class).
    """
    base = Path(project_dir)
    candidate = workspace_dir(base)
    if is_workspace(base) and not _is_left_over(base, candidate):
        return base
    if _has_paper(base) and not (candidate / "00_shared").is_dir():
        return base  # .scitex/writer holds only what runs left there
    if candidate.exists() or (base / WORKSPACE_RELPATH).exists():
        return candidate
    if base.exists():
        raise NotAWriterWorkspaceError(
            f"{base} is not a scitex-writer project: no .scitex/writer workspace "
            f"under it and no 00_shared/ in it. Expected the writer workspace at "
            f"{candidate} (run `scitex-writer create-project` first), "
            f"or pass that directory directly."
        )
    # base itself does not exist at all — let the caller's existence check /
    # this error name the missing path.
    raise NotAWriterWorkspaceError(
        f"path does not exist: {base}. If it is a project root, its writer "
        f"workspace would be at {candidate}."
    )


def _is_left_over(root: Path, workspace: Path) -> bool:
    """Whether ``root/00_shared`` holds left-overs and the paper is in ``workspace``."""
    if not (workspace / "00_shared").is_dir():
        return False
    return not _has_paper(root)


def _has_paper(root: Path) -> bool:
    """Whether the documents of a paper lie in ``root`` itself."""
    own = (root / "01_manuscript" / "base.tex", root / "config" / "config_manuscript.yaml")
    return any(path.is_file() for path in own)


#: What ``tables add``, ``figures add`` and ``bib add`` of writer up to 2.63.0
#: wrote beside the workspace when they were given the project folder.
_MISPLACED = (
    "0[12]_*/contents/tables/caption_and_media/*",
    "0[12]_*/contents/figures/caption_and_media/*",
    "00_shared/bib_files/*.bib",
)


def misplaced_files(project_dir: PathLike) -> list[Path]:
    """Files that an older writer put beside the workspace, so no PDF has them.

    Empty for a workspace, and for files that lie in the workspace with the same
    content. Nothing is moved.
    """
    root = Path(project_dir)
    workspace = workspace_dir(root)
    if not _is_left_over(root, workspace):
        return []
    found = sorted(p for pattern in _MISPLACED for p in root.glob(pattern) if p.is_file())
    return [path for path in found if not _is_there(path, workspace / path.relative_to(root))]


def _is_there(path: Path, other: Path) -> bool:
    try:
        return other.is_file() and other.read_bytes() == path.read_bytes()
    except OSError:
        return False


def _copy_line(root: Path, names: list[Path], workspace: Path) -> str:
    """The command that copies these files, and no others, over."""
    steps = []
    for folder in sorted({name.parent for name in names}):
        to = shlex.quote(f"{workspace / folder}/")
        files = " ".join(shlex.quote(str(root / n)) for n in names if n.parent == folder)
        steps.append(f"mkdir -p {to} && cp -n {files} {to}")
    return " && ".join(steps)


def misplaced_notice(project_dir: PathLike) -> Optional[str]:
    """What to tell the author about :func:`misplaced_files`; None without any."""
    root = Path(project_dir)
    files = misplaced_files(root)
    if not files:
        return None
    workspace = workspace_dir(root)
    names = [path.relative_to(root) for path in files]
    taken = [name for name in names if (workspace / name).exists()]
    new = [name for name in names if name not in taken]
    lines = [
        f"{len(names)} file(s) of this paper are not in the PDF. An older writer put them "
        f"beside the writer folder {workspace}:",
        *(f"  {root / name}" for name in names),
    ]
    if new:
        lines.append("To bring them over: " + _copy_line(root, new, workspace))
    if taken:
        lines.append("These have another content there and are not replaced; compare them by hand:")
        lines += [f"  {workspace / name}" for name in taken]
    lines.append("Nothing was moved. This note goes away when the files are over or deleted.")
    return "\n".join(lines)


class NotAWriterWorkspaceError(ValueError):
    """Raised when a path is neither a project root with a workspace nor a
    workspace itself. Carries a message naming both the given path and the
    expected workspace, so the failure reads as a root-vs-workspace
    explanation rather than a bare ``FileNotFoundError``."""


# ---------------------------------------------------------------------------
# The ENGINE lives in the installed package, never in the project.
#
# Operator decision (2026-11-29): upgrading Writer is `pip install -U
# scitex-writer` and nothing else. A project used to carry a full copy of the
# engine (`compile.sh`, `scripts/`, `config/load_config.sh`), and keeping those
# copies in step took a content-hashed refresh, a re-vendor command and a
# freshness check -- and still let workspaces compile with stale scripts
# (2026-09-14 hub repro). Now every compile runs the installed package's engine
# against the project, and the project holds only what the author owns:
# manuscript text, styles, media and the config YAML.
# ---------------------------------------------------------------------------

ENGINE_RELPATHS = (
    Path("compile.sh"),
    Path("scripts"),
    Path("config") / "load_config.sh",
)
"""Engine-owned paths, relative to the engine root -- and, in a project created
before 2.49, the vendored copies a project may still carry."""

ENGINE_ROOT_ENV = "SCITEX_WRITER_ENGINE_ROOT"
"""Names the engine explicitly; the compile scripts export it to each other."""

PYTHON_ENV = "SCITEX_WRITER_PYTHON"
"""The interpreter the engine runs its Python steps with (default: the one
scitex-writer is installed in, see :func:`engine_env`)."""

LOG_RELPATH = Path("logs")
"""Where the engine's per-step logs go, relative to the WORKSPACE."""

_SCRIPTS_SENTINEL = ".scitex_writer_scripts_version"
"""Marker the retired vendored-script refresh left in ``<workspace>/scripts``."""

_VENDOR_STAMP_RELPATH = Path("00_shared") / ".scitex-writer-vendored-version"
"""Stamp the retired re-vendor wrote (the version the copied engine came from)."""


class EngineNotFoundError(RuntimeError):
    """The installed package carries no engine (a stripped or broken install)."""


def engine_root() -> Path:
    """The installed package's engine root (holds ``compile.sh``, ``scripts/``,
    ``config/load_config.sh``).

    ``SCITEX_WRITER_ENGINE_ROOT`` names another engine explicitly (a checkout
    under development, or a test's own engine); it must be an existing
    directory. Otherwise this resolves for both install modes: a wheel
    force-includes the three into the package directory; an editable install
    runs from the repository root.

    Raises
    ------
    EngineNotFoundError
        Naming the places looked at, when none carries the engine.
    """
    override = os.environ.get(ENGINE_ROOT_ENV)
    if override:
        if not Path(override).is_dir():
            raise EngineNotFoundError(
                f"{ENGINE_ROOT_ENV}={override} is not a directory. Unset it to use "
                "the installed package's engine."
            )
        return Path(override).resolve()

    return _bundled_engine_root()


def _bundled_engine_root() -> Path:
    import scitex_writer

    pkg = Path(scitex_writer.__file__).resolve().parent
    candidates = (pkg, pkg.parents[1])
    for candidate in candidates:
        if all((candidate / rel).exists() for rel in ENGINE_RELPATHS):
            return candidate
    raise EngineNotFoundError(
        "the installed scitex-writer carries no compile engine (looked for "
        f"{', '.join(str(r) for r in ENGINE_RELPATHS)} under "
        f"{' and '.join(str(c) for c in candidates)}). Reinstall it: "
        "`pip install --force-reinstall scitex-writer`."
    )


def package_scripts_dir(*, bundled: bool = False) -> Optional[Path]:
    """Resolve engine scripts, optionally ignoring the local engine override."""
    try:
        root = _bundled_engine_root() if bundled else engine_root()
    except EngineNotFoundError:
        return None
    return root / "scripts"


def engine_script(doc_type: str) -> Path:
    """The installed engine's compile script for ``doc_type``.

    Run it with :func:`engine_env` so it knows which project to compile.

    Examples
    --------
    >>> engine_script("manuscript").name
    'compile_manuscript.sh'
    """
    return engine_root() / compile_script_relpath(doc_type)


def engine_env(workspace: PathLike, base: Optional[dict] = None) -> dict:
    """Environment that points the installed engine at ``workspace``.

    Sets ``SCITEX_WRITER_ENGINE_ROOT`` (where the scripts are),
    ``SCITEX_WRITER_PROJECT_ROOT`` and the retired ``PROJECT_ROOT`` (what to
    compile), and ``SCITEX_WRITER_LOG_DIR`` (``<workspace>/logs``, created), so
    nothing is ever written into the package directory.

    The result is built from an allow-list of the caller's variables plus
    the TeX confinement settings; it is the whole environment of the engine.
    """
    # An allow-listed environment with the TeX confinement settings, never
    # the caller's whole environment (see _compile/_confine.py).
    from ._compile._confine import engine_base_env

    env = engine_base_env(base)
    ws = Path(workspace).resolve()
    log_dir = ws / LOG_RELPATH
    log_dir.mkdir(parents=True, exist_ok=True)
    env[ENGINE_ROOT_ENV] = str(engine_root())
    env["SCITEX_WRITER_PROJECT_ROOT"] = str(ws)
    env["PROJECT_ROOT"] = str(ws)
    env["SCITEX_WRITER_LOG_DIR"] = str(log_dir)
    # The engine's Python steps run under the interpreter scitex-writer is
    # installed in -- the one that has its dependencies -- not whatever
    # `python3` comes first on PATH. An explicit SCITEX_WRITER_PYTHON wins.
    env.setdefault(PYTHON_ENV, sys.executable)
    return env


# The pre-2.49 migration lives in its own module; re-exported here so the
# layout API stays importable from one place.
from ._project._vendored_engine import (  # noqa: E402 -- needs the names above
    is_pristine_engine_copy,
    prune_vendored_engine,
    vendored_engine_paths,
)


# EOF
