#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/update.py

"""Public API for updating a scitex-writer project's engine files."""

from __future__ import annotations

from typing import Optional

from ._mcp.handlers._update import update_project as _update_project


def project(
    project_dir: str = ".",
    branch: Optional[str] = None,
    tag: Optional[str] = None,
    dry_run: bool = True,
    force: bool = False,
    allow_outdated: bool = False,
) -> dict:
    """Update template files in an existing scitex-writer project.

    Syncs templates from the installed scitex-writer package (or GitHub if
    branch/tag is specified), and removes the compile-engine copies
    (``compile.sh``, ``scripts/``, ``config/load_config.sh``) that projects
    created before 2.49 carry: the engine runs from the installed package, so
    upgrading Writer is ``pip install -U scitex-writer``. User content is never
    modified.

    The vendor source is the INSTALLED package, so running this on an outdated
    scitex-writer would copy a stale engine and report success. When the source
    can be proven outdated this refuses and returns the upgrade command; pass
    ``allow_outdated=True`` to override.

    Files synced (template only):
        - 00_shared/latex_styles/     (LaTeX style files)
        - 01_manuscript/base.tex, 02_supplementary/base.tex, etc.
        - Makefile

    User content preserved (never touched):
        - 00_shared/ (authors, title, keywords, bibliography, claims)
        - 01_manuscript/contents/
        - 02_supplementary/contents/
        - 03_revision/contents/
        - GITIGNORED/, config/

    Parameters
    ----------
    project_dir : str
        Path to the scitex-writer project to update (default: current directory).
    branch : str, optional
        Pull from a specific template branch. Triggers GitHub clone.
    tag : str, optional
        Pull from a specific template tag/version. Triggers GitHub clone.
    dry_run : bool
        If True, report what would change without modifying any files.
    force : bool
        If True, skip the uncommitted-changes git safety check.

    Returns
    -------
    dict
        - success (bool)
        - version (str): package version
        - modified (list[str]): files that differ
        - added (list[str]): new files
        - unchanged (list[str]): identical files
        - backup_dir (str or None): path to backup
        - updated_paths (list[str]): legacy compat (modified + added)
        - dry_run (bool)
        - message (str)
        - error (str, only on failure)

    Examples
    --------
    >>> import scitex_writer as sw
    >>> sw.update.project("~/proj/my-paper", dry_run=True)
    >>> sw.update.project("~/proj/my-paper")
    >>> sw.update.project("~/proj/my-paper", tag="v2.7.1")
    """
    return _update_project(
        project_dir,
        branch=branch,
        tag=tag,
        dry_run=dry_run,
        force=force,
        allow_outdated=allow_outdated,
    )


__all__ = ["project"]

# EOF
