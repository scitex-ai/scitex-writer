#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_project/_workspace_files.py

"""Files a new workspace gets from the INSTALLED package, not the template.

The template is the scitex-writer repository itself, so two of the files a
sparse clone brought into a project described the repository, not the project:

* ``.gitignore`` -- the developer ignore list of the package repository. It
  ignores ``**/*.png``, ``**/*.csv``, ``**/*.jpg``, ``**/*.pdf``, ``**/*.txt``
  and ``*old*`` (large-file and scratch rules for a code repo), so the figure
  and table media the compile gates require stayed untracked in the project.
* ``00_shared/scitex_writer_version.tex`` -- the provenance stamp, committed in
  the template at whatever version last touched it (2.13.4), so a project
  created by 2.45 claimed to have been built by 2.13.4 until its first compile.

Both are written here, at creation, by the package that creates the project,
together with the workspace ``config.yaml`` that holds the new-project
defaults (:data:`WORKSPACE_CONFIG`).
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from scitex_logging import getLogger

logger = getLogger(__name__)

#: Relative path of the provenance stamp inside a workspace.
VERSION_STAMP_RELPATH = Path("00_shared") / "scitex_writer_version.tex"

#: The workspace ``.gitignore``. Only GENERATED files are ignored: everything an
#: author puts under ``contents/`` -- figure images, table CSVs, PDFs -- is
#: source, and the figure-media / media-provenance gates need it tracked.
WORKSPACE_GITIGNORE = """\
# scitex-writer workspace -- written by `scitex-writer create-project`.
#
# Only GENERATED files are ignored. Figure media (png/jpg/pdf/svg/tif) and
# table data (csv/xlsx) under contents/ are manuscript SOURCE: the
# figure-media and media-provenance gates need them tracked, so do not add
# blanket rules such as **/*.png or **/*.csv here.

# LaTeX build by-products
*.aux
*.bbl
*.bcf
*.blg
*.fdb_latexmk
*.fls
*.lof
*.log
*.lot
*.out
*.run.xml
*.synctex.gz
*.toc
*.xdv
*-blx.bib

# Engine outputs regenerated on every compile
logs/
**/archive/
**/export/
**/contents/figures/compiled/
**/contents/tables/compiled/
**/jpg_for_compilation/*
!**/jpg_for_compilation/.gitkeep

# Per-workspace runtime state (caches, compile banner)
.scitex/writer/runtime/
.scitex/writer/.citation_banner.tex
.update_backup/

# Editors / OS
__pycache__/
.DS_Store
*~
"""


#: The workspace ``config.yaml`` a NEW project starts with. Only defaults that
#: differ from the engine's built-in ones belong here; an existing project never
#: gets this file, so its behaviour does not change on upgrade.
WORKSPACE_CONFIG = """\
# scitex-writer workspace config -- written by `scitex-writer create-project`.

# Provenance marks (scitex-clew): the "Provenance marks" box at the top of the
# manuscript, a badge "N claims, M unverified", and a coloured wavy underline
# on every \\clewval{id} value. Shown only when the project has Clew claims.
# `off` hides all of it; a mapping picks parts, e.g.
#   clew_presentation: {markers: true, badge: true, intro: false}
clew_presentation: on
"""


def write_workspace_config(workspace: Path) -> Path | None:
    """Write the new-project ``config.yaml``; never replace an existing one."""
    target = Path(workspace) / "config.yaml"
    if target.exists():
        return None
    target.write_text(WORKSPACE_CONFIG, encoding="utf-8")
    return target


def write_workspace_gitignore(workspace: Path) -> Path:
    """Replace the template repository's ``.gitignore`` with the workspace one."""
    target = Path(workspace) / ".gitignore"
    target.write_text(WORKSPACE_GITIGNORE, encoding="utf-8")
    return target


def stamp_workspace_version(workspace: Path) -> Optional[str]:
    """Write the installed version into the workspace's provenance stamp.

    Uses the same resolver and renderer as every compile
    (``_version_truth.stamp_version`` / ``project_stamp_tex``), so the stamp a
    project is born with is the one its first compile would write.

    When the version cannot be established (more than one installed
    distribution claims the name), no version is stated: the template's stamp
    is removed rather than left asserting a version that did not create the
    project, and the first compile reports the ambiguity loudly. Returns the
    stamped version, or ``None`` when nothing was stamped.
    """
    from .._mcp.handlers._version_truth import project_stamp_tex, stamp_version

    workspace = Path(workspace)
    target = workspace / VERSION_STAMP_RELPATH
    try:
        version = stamp_version()
    except RuntimeError as exc:
        target.unlink(missing_ok=True)
        logger.warning(f"Workspace created without a version stamp: {exc}")
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(project_stamp_tex(workspace, version), encoding="utf-8")
    return version


__all__ = [
    "VERSION_STAMP_RELPATH",
    "WORKSPACE_CONFIG",
    "WORKSPACE_GITIGNORE",
    "stamp_workspace_version",
    "write_workspace_config",
    "write_workspace_gitignore",
]

# EOF
