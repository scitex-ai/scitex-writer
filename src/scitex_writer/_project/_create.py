#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_project/_create.py

"""
Project creation logic for writer module.

Handles creating new writer projects from template. The template is the one the
installed package carries (:mod:`._template`), so a new project needs no network
and always matches the engine that compiles it. Git is asked for a template only
when the caller names another one: a branch, a tag, a repository, or the
``origin`` strategy, which keeps the template's own history.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Callable, Optional

from scitex_logging import getLogger

from ._template import copy_template
from ._workspace_files import (
    stamp_workspace_version,
    write_workspace_config,
    write_workspace_gitignore,
)

logger = getLogger(__name__)

# Template repository URL.
#
# canonical source of truth is the scitex-ai org (where releases land), NOT the
# historical personal repo. A workspace starts as a clone of this template with
# the compile engine removed: the engine runs from the installed package
# (scitex_writer.workspace_layout.engine_root), so a workspace never carries a
# copy that could go stale.
TEMPLATE_REPO_URL = "https://github.com/scitex-ai/scitex-writer.git"

# The template branch a DEVELOPMENT install clones when a template repository is
# named without a branch or tag.
# A released install clones the tag of its own version instead
# (:func:`default_template_ref`): the installed engine compiles the workspace,
# so the template must come from the same release, not from whatever develop
# holds today.
DEFAULT_TEMPLATE_BRANCH = "develop"

_RELEASE_VERSION = re.compile(r"\d+\.\d+\.\d+")


def default_template_ref(
    version: Optional[str] = None, editable: Optional[bool] = None
) -> tuple[str, Optional[str]]:
    """The ref to clone from a named template repository, and a warning.

    A released scitex-writer ``X.Y.Z`` clones the tag ``vX.Y.Z``: the template
    files match the engine that will compile them. A development install --
    an editable checkout (whose version string is whatever the checkout's
    pyproject says, not a release it matches), or a non-release version such
    as ``2.52.0.dev3`` or ``0.0.0+local`` -- clones
    :data:`DEFAULT_TEMPLATE_BRANCH`, with a warning saying so.

    Parameters
    ----------
    version : str, optional
        Defaults to the installed ``scitex_writer.__version__``.
    editable : bool, optional
        Defaults to whether the installed scitex-writer is an editable install.

    Returns
    -------
    tuple of (str, str or None)
        The ref, and a warning to show (``None`` for a release).

    Examples
    --------
    >>> default_template_ref("2.51.9", editable=False)
    ('v2.51.9', None)
    >>> default_template_ref("2.52.0.dev3", editable=False)[0]
    'develop'
    >>> default_template_ref("2.51.9", editable=True)[0]
    'develop'
    """
    if version is None:
        from .. import __version__ as version
    if editable is None:
        editable = _is_editable_install()
    if _RELEASE_VERSION.fullmatch(version) and not editable:
        return f"v{version}", None
    kind = "an editable install" if editable else "not a release"
    return DEFAULT_TEMPLATE_BRANCH, (
        f"scitex-writer {version} is {kind}, so the template comes from its "
        f"'{DEFAULT_TEMPLATE_BRANCH}' branch and may not match this engine. "
        "Pass --tag to pin it."
    )


def _is_editable_install() -> bool:
    """True when scitex-writer is installed in editable mode (PEP 610)."""
    import json
    from importlib import metadata

    try:
        raw = metadata.distribution("scitex-writer").read_text("direct_url.json")
        return bool(raw and json.loads(raw).get("dir_info", {}).get("editable"))
    except Exception:  # not installed as a distribution, or unreadable metadata
        return False


#: Environment variable naming an alternate template source (any URL or path
#: ``git clone`` accepts: a mirror, a Gitea copy, a local bare repository).
TEMPLATE_URL_ENV = "SCITEX_WRITER_TEMPLATE_URL"

#: What a workspace takes from the template repository: the manuscript tree,
#: the config YAML and the two files that describe it. The template is the
#: scitex-writer repository itself, so a whole clone also brought the package
#: source, tests, docs and tooling (~45 MB against ~1.5 MB of manuscript) into
#: every project, and a host pushed all of it to the project's remote.
WORKSPACE_TEMPLATE_DIRS = (
    "00_shared",
    "01_manuscript",
    "02_supplementary",
    "03_revision",
    "config",
)
WORKSPACE_TEMPLATE_FILES = (".gitignore", "README.md")


def names_another_template(
    git_strategy: Optional[str] = None,
    branch: Optional[str] = None,
    tag: Optional[str] = None,
    template_url: Optional[str] = None,
) -> bool:
    """Whether the caller asks for a template other than the installed one.

    A branch, a tag, a repository (the argument or
    ``$SCITEX_WRITER_TEMPLATE_URL``), or ``origin``: the template with its own
    Git history, for working on the template itself.
    """
    return bool(
        branch
        or tag
        or template_url
        or os.environ.get(TEMPLATE_URL_ENV)
        or git_strategy == "origin"
    )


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

    The template comes from the installed package, without a network, unless
    ``branch``, ``tag`` or ``template_url`` names another one.

    Args:
        project_dir: Path to project directory (will be created)
        git_strategy: Git initialization strategy (optional)
            - 'child': Create isolated git in project directory (default)
            - 'parent': Use parent git repository (the template's .git is
              removed so the enclosing repository tracks the files)
            - 'origin': Preserve template's original git history (a clone)
            - None or 'none': Disable git initialization
        branch: Specific branch of the template repository to clone (optional).
            Mutually exclusive with tag.
        tag: Specific tag/release of the template repository to clone (optional).
            Mutually exclusive with branch.
        template_url: Template repository to clone (optional). Defaults to
            ``$SCITEX_WRITER_TEMPLATE_URL``; :data:`TEMPLATE_REPO_URL` when only
            a branch or tag is named.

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

        if not names_another_template(git_strategy, branch, tag, template_url):
            copy_template(project_path)
        elif not _clone_named_template(
            project_path, git_strategy, branch or tag, template_url
        ):
            return False

        if git_strategy != "origin":
            from ..workspace_layout import prune_vendored_engine

            # The template repository carries the engine; the project must not.
            prune_vendored_engine(project_path)
            drop_escaping_links(project_path)
            # The template's .gitignore and version stamp describe the
            # scitex-writer repository; the project gets its own.
            write_workspace_gitignore(project_path)
            stamp_workspace_version(project_path)
            # New-project defaults (provenance marks on); never overwrites.
            write_workspace_config(project_path)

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
            _commit_new_project(project_path)
        # "origin" keeps the template's git history as-is

        logger.info(f"Successfully created writer project at {project_path}")
        return True

    except Exception as e:
        logger.error(f"Failed to initialize writer directory: {e}")
        return False


def _commit_new_project(project_path: Path) -> None:
    """A repository of its own for the project, with its first commit.

    The project is complete without one, so a machine without Git, or a Git
    without a user name, is reported and nothing is undone.
    """
    try:
        for args in (
            ["init"],
            ["add", "."],
            ["commit", "-m", "Initial commit from scitex-writer template"],
        ):
            if not _run_git(args, cwd=project_path):
                return
    except FileNotFoundError:
        logger.warning(f"git is not installed: {project_path} has no Git repository.")


def _clone_named_template(
    project_path: Path,
    git_strategy: Optional[str],
    explicit: Optional[str],
    template_url: Optional[str],
) -> bool:
    """Clone the template the caller named (:func:`names_another_template`)."""
    if explicit:
        ref = explicit
    else:
        # The tag of the installed release, so the template matches the engine
        # that compiles it (develop only for a development install).
        ref, warning = default_template_ref()
        if warning:
            logger.warning(warning)
    url = resolve_template_url(template_url)
    ok = _clone_template(url, ref, project_path, git_strategy)
    if not ok and not explicit and ref != DEFAULT_TEMPLATE_BRANCH:
        # A mirror or offline copy may carry branches but not this tag.
        logger.warning(
            f"The template at {url} has no tag {ref}; using its "
            f"'{DEFAULT_TEMPLATE_BRANCH}' branch instead, which may not "
            "match this scitex-writer. Pass --tag to pin it."
        )
        shutil.rmtree(project_path, ignore_errors=True)
        ok = _clone_template(url, DEFAULT_TEMPLATE_BRANCH, project_path, git_strategy)
    return ok


def _clone_template(
    url: str, ref: str, project_path: Path, git_strategy: Optional[str]
) -> bool:
    """Clone ``ref`` of the template into ``project_path``.

    "origin" keeps the template whole (it is for working ON the template);
    every other strategy makes a project, which gets only the workspace tree.
    """
    if git_strategy == "origin":
        return _run_git(["clone", "--branch", ref, url, str(project_path)])
    return _clone_workspace_tree(url, ref, project_path)


def _run_git(args: list, cwd: Optional[Path] = None) -> bool:
    """Run ``git <args>``; log stderr and return False on failure."""
    result = subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        logger.error(f"git {args[0]} failed: {result.stderr.strip()}")
        return False
    return True


def _clone_workspace_tree(url: str, ref: str, project_path: Path) -> bool:
    """Shallow, sparse clone of ``ref`` holding only the workspace paths.

    ``--depth 1`` and ``--filter=blob:none`` keep history and other trees off
    the wire; the sparse checkout writes only the workspace paths. A local
    path template ignores depth/filter (git hard-links it instead), and the
    sparse checkout still limits what lands in the project.
    """
    if not _run_git(
        [
            "clone",
            "--depth",
            "1",
            "--filter=blob:none",
            "--no-checkout",
            "--branch",
            ref,
            url,
            str(project_path),
        ]
    ):
        return False
    patterns = [f"/{d}/" for d in WORKSPACE_TEMPLATE_DIRS]
    patterns += [f"/{f}" for f in WORKSPACE_TEMPLATE_FILES]
    return _run_git(
        ["sparse-checkout", "set", "--no-cone", *patterns], cwd=project_path
    ) and _run_git(["checkout", ref], cwd=project_path)


def drop_escaping_links(workspace: Path) -> list[Path]:
    """Remove symlinks that are absolute or point outside ``workspace``.

    A template link to its author's home (``/home/<user>/...``) names a path
    on another machine: in a project it is dead at best and leaks that path
    to every collaborator at worst. Links that stay inside the workspace
    (``latex_styles`` -> ``../../00_shared/latex_styles``) are kept.
    """
    workspace = Path(workspace)
    root = workspace.resolve()
    removed: list[Path] = []
    for current, dirnames, filenames in os.walk(workspace, followlinks=False):
        if ".git" in dirnames:
            dirnames.remove(".git")
        for name in [*dirnames, *filenames]:
            path = Path(current) / name
            if not path.is_symlink():
                continue
            target = os.readlink(path)
            lexical = os.path.normpath(os.path.join(current, target))
            inside = not os.path.isabs(target) and Path(lexical).resolve(
                strict=False
            ).is_relative_to(root)
            if not inside:
                path.unlink()
                removed.append(path)
    return removed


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
    "WORKSPACE_TEMPLATE_DIRS",
    "WORKSPACE_TEMPLATE_FILES",
    "clone_writer_project",
    "default_template_ref",
    "drop_escaping_links",
    "ensure_project_exists",
    "names_another_template",
    "resolve_template_url",
]

# EOF
