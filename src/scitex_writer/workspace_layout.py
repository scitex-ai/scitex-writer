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
from pathlib import Path
from typing import Optional, Union

__all__ = [
    "WORKSPACE_RELPATH",
    "SHELL_SCRIPTS_RELPATH",
    "COMPILE_SCRIPT_RELPATHS",
    "ENGINE_RELPATHS",
    "ENGINE_ROOT_ENV",
    "LOG_RELPATH",
    "workspace_dir",
    "compile_script_relpath",
    "is_workspace",
    "resolve_workspace",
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
    return p.name == WORKSPACE_RELPATH.name and p.parent.name == WORKSPACE_RELPATH.parts[0]


def resolve_workspace(project_dir: PathLike) -> Path:
    """Return the writer WORKSPACE for the project a caller named.

    The contract (scitex-hub leaf-v2 mount, 2026-09-14): the hub hands every
    leaf the PROJECT ROOT; the leaf owns root→workspace. This is the single
    entry the leaf uses to turn "whatever root-ish path I was given" into the
    workspace, tolerant of both spellings:

    * given a PROJECT ROOT  → return :func:`workspace_dir` of it;
    * given the WORKSPACE   → return it as is (has ``00_shared/``, or its tail
      is ``.scitex/writer``);
    * given a directory that is neither (no workspace, no ``00_shared/``) →
      raise :class:`NotAWriterWorkspaceError` naming BOTH the path given and
      the workspace that would be expected under it — never a bare
      ``FileNotFoundError`` downstream (the 2026-08/2026-09 defect class).
    """
    base = Path(project_dir)
    if is_workspace(base):
        return base
    candidate = workspace_dir(base)
    if candidate.exists() or (base / WORKSPACE_RELPATH).exists():
        return candidate
    if base.exists():
        raise NotAWriterWorkspaceError(
            f"{base} is not a scitex-writer project: no .scitex/writer workspace "
            f"under it and no 00_shared/ in it. Expected the writer workspace at "
            f"{candidate} (run `scitex-writer init` / ensure_workspace first), "
            f"or pass that directory directly."
        )
    # base itself does not exist at all — let the caller's existence check /
    # this error name the missing path.
    raise NotAWriterWorkspaceError(
        f"path does not exist: {base}. If it is a project root, its writer "
        f"workspace would be at {candidate}."
    )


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


def package_scripts_dir() -> Optional[Path]:
    """The installed engine's ``scripts/`` directory, or ``None`` if absent."""
    try:
        return engine_root() / "scripts"
    except EngineNotFoundError:
        return None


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
    """
    env = dict(os.environ if base is None else base)
    ws = Path(workspace).resolve()
    log_dir = ws / LOG_RELPATH
    log_dir.mkdir(parents=True, exist_ok=True)
    env[ENGINE_ROOT_ENV] = str(engine_root())
    env["SCITEX_WRITER_PROJECT_ROOT"] = str(ws)
    env["PROJECT_ROOT"] = str(ws)
    env["SCITEX_WRITER_LOG_DIR"] = str(log_dir)
    return env


def vendored_engine_paths(workspace: PathLike) -> list[Path]:
    """Engine copies a workspace created before 2.49 still carries.

    ``compile.sh``, ``config/load_config.sh``, the retired vendor stamp and
    refresh marker, and
    every file under ``scripts/`` whose path the installed engine also owns,
    plus everything under ``scripts/shell`` and ``scripts/python`` (wholly
    engine; older releases shipped files that have since been retired). A file
    the author added elsewhere under ``scripts/`` is NOT listed.
    """
    ws = Path(workspace)
    found: list[Path] = []
    for rel in (
        Path("compile.sh"),
        Path("config") / "load_config.sh",
        _VENDOR_STAMP_RELPATH,
    ):
        if (ws / rel).is_file() or (ws / rel).is_symlink():
            found.append(ws / rel)
    ws_scripts = ws / "scripts"
    if not ws_scripts.is_dir() or ws_scripts.is_symlink():
        return found
    engine_scripts = package_scripts_dir()
    wholly_engine = ("shell", "python")
    for path in sorted(ws_scripts.rglob("*")):
        if path.is_dir() and not path.is_symlink():
            continue
        rel = path.relative_to(ws_scripts)
        if (
            rel.name == _SCRIPTS_SENTINEL
            or rel.parts[0] in wholly_engine
            or (engine_scripts is not None and (engine_scripts / rel).exists())
        ):
            found.append(path)
    return found


def prune_vendored_engine(workspace: PathLike, dry_run: bool = False) -> list[Path]:
    """Remove the vendored engine copies from a workspace; return what went.

    The one-time migration for projects created before the package became the
    engine. Compiles ignore these copies either way; removing them makes the
    project say what it is. Only paths from :func:`vendored_engine_paths` are
    removed, each re-checked to resolve inside the workspace, then any
    directory under ``scripts/`` left empty. Refuses a workspace reached
    through a symlink, and the engine root itself (the scitex-writer
    repository is a workspace too).
    """
    ws = Path(workspace)
    if ws.is_symlink():
        raise ValueError(f"refusing to prune through a symlinked workspace: {ws}")
    try:
        if ws.resolve() == engine_root().resolve():
            raise ValueError(f"refusing to prune the engine itself: {ws}")
    except EngineNotFoundError:
        pass
    targets = [p for p in vendored_engine_paths(ws) if is_inside(p.parent, ws)]
    if dry_run:
        return targets
    removed: list[Path] = []
    for path in targets:
        try:
            path.unlink()
            removed.append(path)
        except FileNotFoundError:
            continue
    ws_scripts = ws / "scripts"
    if ws_scripts.is_dir() and not ws_scripts.is_symlink():
        for directory in sorted(
            (d for d in ws_scripts.rglob("*") if d.is_dir() and not d.is_symlink()),
            key=lambda d: len(d.parts),
            reverse=True,
        ):
            if not any(directory.iterdir()):
                directory.rmdir()
        if not any(ws_scripts.iterdir()):
            ws_scripts.rmdir()
    return removed


def is_inside(child: PathLike, parent: PathLike) -> bool:
    """True when ``child`` is ``parent`` or lives under it, AFTER resolution.

    The containment predicate for every write this package performs inside
    somebody else's project. Resolution is the point: a plain textual prefix
    check would accept ``<parent>/../elsewhere`` and a link to anywhere, which
    is exactly the shape that let a symlinked workspace redirect the
    vendored-script refresh out of the project (2026-09-17 review finding).

    Lives here rather than beside its callers because ``workspace_layout`` owns
    what a workspace path MEANS; callers that write use this instead of
    re-deriving it.
    """
    child_path, parent_path = Path(child).resolve(), Path(parent).resolve()
    return child_path == parent_path or parent_path in child_path.parents


def _open_or_make_dir(parent_fd: int, name: str) -> Optional[int]:
    """Open ``name`` under ``parent_fd`` as a directory, creating it if absent.

    ``O_NOFOLLOW`` refuses a symlinked component, and ``dir_fd`` keeps every
    lookup relative to an already-open descriptor — so a path can be swapped for
    a link after any earlier check without redirecting this open. Returns the new
    fd, or ``None`` when the component exists as something other than a real
    directory (a symlink, a file) or cannot be created.
    """
    try:
        return os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
    except FileNotFoundError:
        pass
    except OSError:
        return None  # ELOOP (a symlink), ENOTDIR, EACCES ...
    try:
        os.mkdir(name, dir_fd=parent_fd)
    except FileExistsError:
        pass  # raced with another writer; the open below decides
    except OSError:
        return None
    try:
        return os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
    except OSError:
        return None


def _write_under(root: Path, rel_parts: tuple, data: bytes, mode: int = 0o644) -> bool:
    """Write ``root/rel_parts`` with descriptor-relative, no-follow operations.

    THE WRITE BOUNDARY, and the reason this is not a pathname check: a check
    followed by ``shutil.copy2(path)`` is a race — a reviewer swapped an
    already-checked destination parent for an external symlink in that window and
    the copy followed it out of the workspace. Here the walk descends by
    ``dir_fd`` with ``O_NOFOLLOW`` at EVERY component, the payload goes to a
    temporary name through an fd obtained the same way, and the final step is
    ``os.rename`` — which REPLACES whatever entry holds the name and never
    follows it. An fd pins an inode, not a name, so swapping a path after this
    point cannot redirect the write.

    Returns ``True`` only when the file is in place; anything else (a symlinked
    component, a file where a directory belongs, an I/O error) returns ``False``
    and leaves nothing behind — callers treat that as an incomplete refresh.
    """
    try:
        root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        return False

    fd = root_fd
    try:
        for part in rel_parts[:-1]:
            child_fd = _open_or_make_dir(fd, part)
            if child_fd is None:
                return False
            os.close(fd)
            fd = child_fd
        name = rel_parts[-1]
        tmp_name = f".{name}.scitex-tmp"
        try:
            tmp_fd = os.open(
                tmp_name,
                os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW,
                mode,
                dir_fd=fd,
            )
        except OSError:
            return False
        try:
            os.write(tmp_fd, data)
        finally:
            os.close(tmp_fd)
        os.rename(tmp_name, name, src_dir_fd=fd, dst_dir_fd=fd)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


def _vendored_script_mode(source: Path) -> int:
    """Public engine scripts keep executable entry points after safe copying.

    Shell entry points also work when wheel/archive extraction drops mode bits.
    User/group write permissions and special mode bits are never imported.
    """
    return 0o755 if source.suffix == ".sh" or source.stat().st_mode & 0o111 else 0o644


# EOF
