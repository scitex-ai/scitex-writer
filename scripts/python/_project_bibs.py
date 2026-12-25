#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_project_bibs.py
# Purpose: The .bib files an author keeps in the project's main folder.

from pathlib import Path
from typing import List

import _confine_rule


def project_bib_files(bib_dir: Path) -> List[Path]:
    """The .bib files in the project's main folder, where authors put theirs.

    ``bib_dir`` is ``00_shared/bib_files`` of the writer folder, which is
    ``<project>/.scitex/writer`` or the project itself; anywhere else there is
    no project to look in. A link that leads out of the project is not read.
    """
    bib_dir = Path(bib_dir).resolve()
    if bib_dir.parts[-2:] != ("00_shared", "bib_files"):
        return []
    workspace = project = bib_dir.parents[1]
    if workspace.parts[-2:] == (".scitex", "writer"):
        project = workspace.parents[1]
    rule = _confine_rule.load()
    root = rule.confinement_root(workspace)
    return sorted(
        path
        for path in project.glob("*.bib")
        if path.is_file() and rule.outside_target(path, root) is None
    )


# EOF
