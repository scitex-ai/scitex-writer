#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_left_out.py

"""Which sections of a paper are not printed yet, for nobody wrote them.

Asks the engine's own script, so the editor and the word counts say what the
compile does.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from scitex_logging import getLogger

from ..workspace_layout import engine_root
from ._confine import engine_base_env
from ._unwritten import LeftOut

logger = getLogger(__name__)

SCRIPT = Path("scripts") / "python" / "_unwritten_rule.py"
_TIMEOUT = 20


def left_out_sections(project_dir, doc_type: str = "manuscript") -> list[LeftOut]:
    """The sections left out of ``doc_type``'s PDF, in the order of the paper.

    A revision letter leaves nothing out. When the sources cannot be read the
    answer is empty and the reason goes to the log: the compile reports it.
    """
    command = [sys.executable, str(engine_root() / SCRIPT), str(project_dir), doc_type]
    try:
        done = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=_TIMEOUT,
            check=True,
            env=engine_base_env(),
        )
    except (OSError, subprocess.SubprocessError) as error:
        reason = getattr(error, "stderr", None) or error
        logger.warning("[writer] left-out sections not known: %s", reason)
        return []
    rows = (line.split("\t") for line in done.stdout.splitlines())
    return [LeftOut(*row) for row in rows if len(row) == 2]


__all__ = ["left_out_sections"]

# EOF
