#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_mcp/handlers/_update/test__handler_project_root.py

"""``update-project`` run from the PROJECT ROOT finds the workspace itself.

``create-project <proj>`` makes the workspace ``<proj>/.scitex/writer`` and
tells the user to work with ``<proj>``; ``update-project`` at ``<proj>`` then
answered "does not look like a scitex-writer project (00_shared/ directory not
found)". It now resolves the workspace, the same way the compile does.
"""

from __future__ import annotations

import os
import subprocess

import pytest

from scitex_writer._mcp.handlers._update._handler import update_project
from scitex_writer._project._create import default_template_ref
from scitex_writer.workspace_layout import engine_root, workspace_dir

_GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
_GIT += ["-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]


@pytest.fixture(autouse=True)
def local_template(tmp_path):
    """Offline template source for a wheel install (which clones the template).

    Tagged like the installed release, on a ``develop`` branch, and named by
    ``$SCITEX_WRITER_TEMPLATE_URL`` for the duration of the test.
    """
    repo = tmp_path / "template"
    (repo / "00_shared").mkdir(parents=True)
    (repo / "00_shared" / "title.tex").write_text("\\title{Template}\n")
    run = {"cwd": repo, "check": True, "capture_output": True}
    subprocess.run(_GIT + ["init", "-q", "-b", "develop"], **run)
    subprocess.run(_GIT + ["add", "-A"], **run)
    subprocess.run(_GIT + ["commit", "-qm", "template"], **run)
    ref = default_template_ref()[0]
    if ref != "develop":
        subprocess.run(_GIT + ["tag", ref], **run)
    key = "SCITEX_WRITER_TEMPLATE_URL"
    saved = os.environ.get(key)
    os.environ[key] = str(repo)
    try:
        yield repo
    finally:
        if saved is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = saved


def _project_root_with_workspace(root):
    """A project root whose workspace still carries a vendored compile.sh."""
    ws = workspace_dir(root)
    (ws / "00_shared").mkdir(parents=True)
    (ws / "00_shared" / "title.tex").write_text("\\title{Mine}\n")
    (ws / "compile.sh").write_bytes((engine_root() / "compile.sh").read_bytes())
    return root


def test_update_at_the_project_root_targets_its_workspace(tmp_path):
    # Arrange
    root = _project_root_with_workspace(tmp_path / "proj")
    # Act
    result = update_project(str(root), dry_run=True, allow_outdated=True)
    # Assert
    assert (result.get("error"), result.get("engine_removed")) == (
        None,
        ["compile.sh"],
    )


def test_update_at_a_directory_without_a_workspace_still_refuses(tmp_path):
    # Arrange
    (tmp_path / "empty").mkdir()
    # Act
    result = update_project(str(tmp_path / "empty"), dry_run=True)
    # Assert
    assert "00_shared/ directory not found" in result["error"]


# EOF
