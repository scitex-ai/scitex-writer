#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_update/_source.py

"""Source resolution: find the scitex-writer package root."""

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from scitex_logging import getLogger

from ._constants import TEMPLATE_REPO_URL

logger = getLogger(__name__)


def find_package_root(branch: Optional[str], tag: Optional[str]) -> tuple[Path, bool]:
    """Return (source_dir, is_temp).

    Finds the scitex-writer package source root: the checkout of an editable
    install, else the template the installed wheel carries. A clone is made only
    of another template the caller names: a branch, a tag, or a repository in
    ``$SCITEX_WRITER_TEMPLATE_URL``.

    Returns
    -------
    source_dir : Path
        Root of the scitex-writer repository to copy from.
    is_temp : bool
        True if source_dir is a temporary clone that must be deleted.
    """
    if branch or tag:
        return _clone_from_github(branch, tag)

    # Try importlib.metadata (editable installs via PEP 610)
    root = _try_importlib_metadata()
    if root:
        return root, False

    # Try .pth file approach (pip editable install)
    root = _try_pth_file()
    if root:
        return root, False

    # Navigate up from this file:
    # _source.py -> _update/ -> handlers/ -> _mcp/ -> scitex_writer/ -> src/ -> repo_root/
    candidate = Path(__file__).resolve().parents[5]
    if is_valid_root(candidate):
        return candidate, False

    from ...._project._create import names_another_template
    from ...._project._template import template_root

    if names_another_template():
        return _clone_from_github(branch, tag)
    return template_root(), False


def is_valid_root(path: Path) -> bool:
    """Check if path looks like a scitex-writer repository root."""
    return (
        path.exists()
        and (path / "src" / "scitex_writer").is_dir()
        and (path / "scripts").is_dir()
        and (path / "compile.sh").is_file()
    )


def read_version(source_dir: Path) -> str:
    """The version of the source: its pyproject.toml, or the installed package."""
    from ...._project._template import PACKAGED

    if source_dir.name == PACKAGED:
        from .... import __version__

        return __version__
    pyproject = source_dir / "pyproject.toml"
    if pyproject.exists():
        try:
            text = pyproject.read_text()
            for line in text.splitlines():
                if line.strip().startswith("version"):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
        except Exception:
            pass
    return "unknown"


def _try_importlib_metadata() -> Optional[Path]:
    """Try to find the package root via importlib.metadata."""
    try:
        import importlib.metadata as _meta
        import json

        dist = _meta.distribution("scitex-writer")
        direct_url = dist.read_text("direct_url.json")
        if direct_url:
            info = json.loads(direct_url)
            url = info.get("url", "")
            if url.startswith("file://"):
                candidate = Path(url.replace("file://", ""))
                if is_valid_root(candidate):
                    return candidate
    except Exception:
        pass
    return None


def _try_pth_file() -> Optional[Path]:
    """Try to find the package root via .pth files."""
    try:
        import site

        dirs = site.getsitepackages()
        try:
            dirs.append(site.getusersitepackages())
        except AttributeError:
            pass
        for site_dir in dirs:
            site_path = Path(site_dir)
            for pth in site_path.glob("_scitex_writer*.pth"):
                src_dir = Path(pth.read_text().strip())
                candidate = src_dir.parent if src_dir.name == "src" else src_dir
                if is_valid_root(candidate):
                    return candidate
    except Exception:
        pass
    return None


def _clone_from_github(branch: Optional[str], tag: Optional[str]) -> tuple[Path, bool]:
    """Clone scitex-writer from GitHub. Returns (path, True).

    Without a branch/tag this is the template of the INSTALLED release (tag
    ``v{__version__}``), the same default ``create-project`` uses; a
    development install, or a template without that tag, gets ``develop``
    with a warning.
    """
    from ...._project._create import DEFAULT_TEMPLATE_BRANCH, default_template_ref

    explicit = branch or tag
    if explicit:
        ref = explicit
    else:
        ref, warning = default_template_ref()
        if warning:
            logger.warning(warning)
    tmp_dir = tempfile.mkdtemp(prefix="scitex_writer_update_")
    tmp_path = Path(tmp_dir)
    result = _clone(ref, tmp_path / "repo")
    if result.returncode != 0 and not explicit and ref != DEFAULT_TEMPLATE_BRANCH:
        logger.warning(
            f"The template has no tag {ref}; using its '{DEFAULT_TEMPLATE_BRANCH}' "
            "branch instead, which may not match this scitex-writer. Pass --tag "
            "to pin it."
        )
        shutil.rmtree(tmp_path / "repo", ignore_errors=True)
        result = _clone(DEFAULT_TEMPLATE_BRANCH, tmp_path / "repo")
    if result.returncode != 0:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise RuntimeError(f"Git clone failed: {result.stderr.strip()}")
    return tmp_path / "repo", True


def _clone(ref: str, dest: Path) -> subprocess.CompletedProcess:
    """Shallow clone of ``ref`` of the template.

    ``$SCITEX_WRITER_TEMPLATE_URL`` names a mirror, as for ``create-project``
    (:func:`scitex_writer._project._create.resolve_template_url`).
    """
    import os

    from ...._project._create import TEMPLATE_URL_ENV

    url = os.environ.get(TEMPLATE_URL_ENV) or TEMPLATE_REPO_URL
    cmd = ["git", "clone", "--depth", "1", "--branch", ref, url, str(dest)]
    return subprocess.run(cmd, capture_output=True, text=True)


# EOF
