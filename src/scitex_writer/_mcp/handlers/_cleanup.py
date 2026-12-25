#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_cleanup.py

"""Cleanup handler: sweep LaTeX build artefacts for one document type.

A pure-Python port of ``scripts/shell/modules/cleanup.sh``. It resolves the
per-doc-type paths from ``config/config_<doc_type>.yaml``:
``paths.doc_root_dir`` (where the PDF is written) and ``paths.doc_log_dir``
(the move target, created if missing), and moves the files LaTeX wrote beside
the PDF into the log directory: ``<doc_type>.<ext>`` and
``<doc_type>_diff.<ext>``, by full name.

Nothing is deleted. The sweep used to delete ``*bak*``, ``#*#``,
``progress.log`` and ``*_v*.pdf`` / ``*_v*.tex``; the compile makes no such
file, so all it ever deleted was the author's (``response_v2.tex``,
``discussion_bak.tex``). Such files are named in ``left_in_place``.

Every move target is ``resolve()``-d and asserted to live INSIDE the project
root. Fail-loud (explicit error dict + actionable hint) on a missing project
dir / config -- never a silent fallback.
"""

import shutil
from pathlib import Path
from typing import Optional

from ..utils import resolve_project_path
from ..._dataclasses import CleanupResult

DOC_DIRS = {
    "manuscript": "01_manuscript",
    "supplementary": "02_supplementary",
    "revision": "03_revision",
}

# Config key paths (the same ones cleanup.sh read via load_config.sh / yq).
_CFG_DOC_ROOT = ("paths", "doc_root_dir")  # -> SCITEX_WRITER_ROOT_DIR
_CFG_LOG_DIR = ("paths", "doc_log_dir")  # -> LOG_DIR

# What LaTeX writes beside the PDF -- the same list as cleanup.sh.
_AUX_EXTS = (
    "log",
    "out",
    "bbl",
    "blg",
    "spl",
    "dvi",
    "toc",
    "stderr",
    "stdout",
    "aux",
    "fls",
    "fdb_latexmk",
    "cb",
    "cb2",
)


def _cfg_get(cfg: dict, path, default=None):
    """Nested dict lookup by a key-tuple; ``default`` if any level is absent."""
    cur = cfg
    for key in path:
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


def _resolve(project_path: Path, rel) -> Optional[Path]:
    """Resolve a config path (possibly ``./``-relative) against the project root."""
    if not rel:
        return None
    rel = str(rel)
    if rel.startswith("./"):
        rel = rel[2:]
    return (project_path / rel).resolve()


def _within(boundary: Path, target: Path) -> bool:
    """True iff ``target`` resolves to a path inside ``boundary`` (guard ``..``)."""
    try:
        target.resolve().relative_to(boundary)
        return True
    except ValueError:
        return False


def _looks_disposable(project_path: Path, doc_root: Path) -> list:
    """Files the sweep once deleted by name, relative to the project: reported."""
    found = {f for p in ("*_v*.pdf", "*_v*.tex") for f in project_path.glob(p)}
    if doc_root.is_dir():
        for pattern in ("*bak*", "#*#", "progress.log"):
            found.update(doc_root.rglob(pattern))
    root = project_path.resolve()
    return sorted(
        f.resolve().relative_to(root).as_posix()
        for f in found
        if f.is_file() and _within(root, f)
    )


def clean(
    project_dir: str, doc_type: str = "manuscript", dry_run: bool = False
) -> dict:
    """Sweep LaTeX build artefacts for ``doc_type`` and return per-category counts.

    Parameters
    ----------
    project_dir : str
        Path to the scitex-writer project directory.
    doc_type : str
        One of 'manuscript' (default), 'supplementary', 'revision'.
    dry_run : bool
        When True, nothing is moved and no directory is created -- the
        returned counts report what WOULD happen (a safe preview).

    Returns
    -------
    dict
        ``{success, aux_moved, left_in_place, log_dir, dry_run, error}`` plus
        the old ``bak_removed``, ``emacs_removed``, ``progress_removed`` and
        ``versioned_removed``, always 0 -- the serialized :class:`CleanupResult`. On failure ``error`` carries an actionable hint
        (fail-loud, never a silent no-op).
    """
    try:
        if doc_type not in DOC_DIRS:
            return {
                "success": False,
                "error": (
                    f"Invalid doc_type '{doc_type}'. "
                    f"Must be one of: {tuple(DOC_DIRS)}"
                ),
            }

        project_path = resolve_project_path(project_dir)
        if not project_path.is_dir():
            return {
                "success": False,
                "error": (
                    f"Project directory not found: {project_path}. "
                    f"Check the path passed as project_dir."
                ),
            }

        config_path = project_path / "config" / f"config_{doc_type}.yaml"
        if not config_path.exists():
            return {
                "success": False,
                "error": (
                    f"Config not found: {config_path}. "
                    f"Run `scitex-writer update-project` or check --doc-type."
                ),
            }
        try:
            import yaml
        except ImportError:
            return {
                "success": False,
                "error": "PyYAML not installed. Fix: pip install pyyaml",
            }
        try:
            cfg = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as e:
            return {"success": False, "error": f"{config_path} is not valid YAML: {e}"}

        # SCITEX_WRITER_ROOT_DIR (where the PDF is) and LOG_DIR (move target).
        doc_root = _resolve(
            project_path, _cfg_get(cfg, _CFG_DOC_ROOT, DOC_DIRS[doc_type])
        )
        log_dir = _resolve(project_path, _cfg_get(cfg, _CFG_LOG_DIR))
        if log_dir is None:
            return {
                "success": False,
                "error": (
                    f"paths.doc_log_dir is missing in {config_path}; "
                    f"cannot resolve the log directory to move aux files into."
                ),
            }

        boundary = project_path.resolve()
        if not _within(boundary, doc_root) or not _within(boundary, log_dir):
            return {
                "success": False,
                "error": (
                    "Refusing to run: doc_root_dir / doc_log_dir resolve OUTSIDE "
                    f"the project root {boundary} (config path escape via '..'?)."
                ),
            }

        # Ensure the log directory exists (mirror the shell's `mkdir -p LOG_DIR`).
        # Skipped in dry-run: a preview must not mutate the filesystem.
        if not dry_run:
            log_dir.mkdir(parents=True, exist_ok=True)

        # Move what LaTeX wrote beside the PDF into LOG_DIR.
        aux_moved = 0
        for stem in (doc_type, f"{doc_type}_diff"):
            for ext in _AUX_EXTS:
                f = doc_root / f"{stem}.{ext}"
                if not f.is_file() or not _within(boundary, f):
                    continue
                dest = log_dir / f.name
                if dest.resolve() == f.resolve():
                    continue  # already sitting in the log dir
                if not dry_run:
                    try:
                        shutil.move(str(f), str(dest))
                    except FileNotFoundError:
                        continue  # raced away -- fine
                aux_moved += 1

        result = CleanupResult(
            success=True,
            aux_moved=aux_moved,
            left_in_place=_looks_disposable(project_path, doc_root),
            log_dir=str(log_dir),
            dry_run=dry_run,
        )
        result.validate()
        return result.to_dict()
    except Exception as e:
        return {"success": False, "error": str(e)}


__all__ = ["clean"]

# EOF
