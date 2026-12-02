#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_project/_create.py

"""
Project creation logic for writer module.

Handles creating new writer projects from template.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable, Optional

from scitex_logging import getLogger

logger = getLogger(__name__)

# Template repository URL.
#
# canonical source of truth is the scitex-ai org (where releases land), NOT the
# historical personal repo. A workspace starts as a clone of this template with
# the compile engine removed: the engine runs from the installed package
# (scitex_writer.workspace_layout.engine_root), so a workspace never carries a
# copy that could go stale.
TEMPLATE_REPO_URL = "https://github.com/scitex-ai/scitex-writer.git"

# The template's default branch when no branch/tag is given. develop is the
# canonical source branch; releases cut tags from it, so a fresh clone tracks
# the latest merged fixes (the refresh keeps the workspace in step regardless).
DEFAULT_TEMPLATE_BRANCH = "develop"

#: Environment variable naming an alternate template source (any URL or path
#: ``git clone`` accepts: a mirror, a Gitea copy, a local bare repository).
TEMPLATE_URL_ENV = "SCITEX_WRITER_TEMPLATE_URL"


def resolve_template_url(template_url: Optional[str] = None) -> str:
    """Return the template source to clone.

    Precedence: the explicit ``template_url`` argument, then the
    ``SCITEX_WRITER_TEMPLATE_URL`` environment variable, then
    :data:`TEMPLATE_REPO_URL`. Lets offline hosts, mirrors and tests clone
    from a local or self-hosted copy instead of GitHub.
    """
    return template_url or os.environ.get(TEMPLATE_URL_ENV) or TEMPLATE_REPO_URL


def clone_writer_project(
    project_dir: str,
    git_strategy: Optional[str] = "child",
    branch: Optional[str] = None,
    tag: Optional[str] = None,
    template_url: Optional[str] = None,
) -> bool:
    """
    Initialize a new writer project directory from scitex-writer template.

    Args:
        project_dir: Path to project directory (will be created)
        git_strategy: Git initialization strategy (optional)
            - 'child': Create isolated git in project directory (default)
            - 'parent': Use parent git repository (the template's .git is
              removed so the enclosing repository tracks the files)
            - 'origin': Preserve template's original git history
            - None or 'none': Disable git initialization
        branch: Specific branch of the template repository to clone (optional)
            If None, clones the default branch. Mutually exclusive with tag.
        tag: Specific tag/release of the template repository to clone (optional)
            If None, clones the default branch. Mutually exclusive with branch.
        template_url: Template repository to clone (optional). Defaults to
            ``$SCITEX_WRITER_TEMPLATE_URL``, then :data:`TEMPLATE_REPO_URL`.

    Returns:
        True if successful, False otherwise

    Examples:
        >>> clone_writer_project("my_paper")
        >>> clone_writer_project("./papers/my_paper")
        >>> clone_writer_project("my_paper", git_strategy="parent")
        >>> clone_writer_project("my_paper", branch="develop")
        >>> clone_writer_project("my_paper", tag="v1.0.0")
    """
    try:
        project_path = Path(project_dir)

        if project_path.exists():
            logger.error(f"Directory already exists: {project_path}")
            return False

        # Build git clone command
        cmd = ["git", "clone"]

        if branch:
            cmd.extend(["--branch", branch])
        elif tag:
            cmd.extend(["--branch", tag])
        else:
            # No explicit branch/tag: clone the canonical default branch
            # (develop) rather than the repo's default (historically main),
            # so a fresh workspace tracks the latest merged fixes.
            cmd.extend(["--branch", DEFAULT_TEMPLATE_BRANCH])

        cmd.extend([resolve_template_url(template_url), str(project_path)])

        # Execute git clone
        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode != 0:
            logger.error(f"Git clone failed: {result.stderr}")
            return False

        # The template repository carries the engine; the project must not.
        # "origin" keeps the template as-is (it is for working ON the template).
        if git_strategy != "origin":
            from ..workspace_layout import prune_vendored_engine

            prune_vendored_engine(project_path)

        # Handle git strategy. Only "origin" keeps the template's own history.
        # "parent" means the enclosing repository tracks the workspace, so the
        # clone's .git must go: left in place, the parent committed the whole
        # workspace as a gitlink (mode 160000) with no .gitmodules -- its
        # repository held a dangling pointer instead of the manuscript, and
        # the nested origin pointed at the template repo, not the project.
        if git_strategy in ("none", "parent") or git_strategy is None:
            git_dir = project_path / ".git"
            if git_dir.exists():
                shutil.rmtree(git_dir)
        elif git_strategy == "child":
            git_dir = project_path / ".git"
            if git_dir.exists():
                shutil.rmtree(git_dir)
            subprocess.run(["git", "init"], cwd=str(project_path), capture_output=True)
            subprocess.run(
                ["git", "add", "."], cwd=str(project_path), capture_output=True
            )
            subprocess.run(
                ["git", "commit", "-m", "Initial commit from scitex-writer template"],
                cwd=str(project_path),
                capture_output=True,
            )
        # "origin" keeps the template's git history as-is

        logger.info(f"Successfully created writer project at {project_path}")
        return True

    except Exception as e:
        logger.error(f"Failed to initialize writer directory: {e}")
        return False


def ensure_project_exists(
    project_dir: Path,
    project_name: str,
    git_strategy: Optional[str] = "child",
    branch: Optional[str] = None,
    tag: Optional[str] = None,
    clone_fn: Optional[Callable[..., bool]] = None,
) -> Path:
    """
    Ensure project directory exists, creating it if necessary.

    Parameters
    ----------
    project_dir : Path
        Path to project directory
    project_name : str
        Name of the project
    git_strategy : str or None
        Git initialization strategy
    branch : str, optional
        Specific branch of template repository to clone. If None, clones the default branch.
        Mutually exclusive with tag parameter.
    tag : str, optional
        Specific tag/release of template repository to clone. If None, clones the default branch.
        Mutually exclusive with branch parameter.

    Returns
    -------
    Path
        Path to the project directory

    Raises
    ------
    RuntimeError
        If project creation fails

    Notes
    -----
    ``clone_fn`` is the template-materialization function; it defaults to
    :func:`clone_writer_project`. Exposed so callers and tests can supply
    an alternate implementation without patching module internals.
    """
    if clone_fn is None:
        clone_fn = clone_writer_project

    if project_dir.exists():
        logger.info(f"Attached to existing project at {project_dir.absolute()}")
        return project_dir

    logger.info(f"Creating new project '{project_name}' at {project_dir.absolute()}")

    # Initialize project directory structure
    success = clone_fn(str(project_dir), git_strategy, branch, tag)

    if not success:
        logger.error(f"Failed to initialize project directory for {project_name}")
        raise RuntimeError(f"Could not create project directory at {project_dir}")

    # Verify project directory was created
    if not project_dir.exists():
        logger.error(f"Project directory {project_dir} was not created")
        raise RuntimeError(f"Project directory {project_dir} was not created")

    logger.info(f"Successfully created project at {project_dir.absolute()}")
    return project_dir


__all__ = [
    "DEFAULT_TEMPLATE_BRANCH",
    "TEMPLATE_REPO_URL",
    "TEMPLATE_URL_ENV",
    "clone_writer_project",
    "ensure_project_exists",
    "resolve_template_url",
]

# EOF
