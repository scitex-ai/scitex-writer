#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_rounded_numbers.py

r"""Say that a project of an older writer still rounds its numbers.

Until 2.61 the template rounded every number of ``\num``, ``\SI``, ``\qty`` and
of ``S`` columns to three figures. A project keeps its own ``packages.tex``, so
a new writer alone does not change that; the compile names the file, and never
edits it.
"""

import re
from pathlib import Path
from typing import Optional

OLD_LINE = r"\sisetup{round-mode=figures,round-precision=3}"
STYLE = Path("00_shared") / "latex_styles" / "packages.tex"

_COMMENT = re.compile(r"(?<!\\)%.*")
_ROUND_MODE = re.compile(r"\\sisetup\{[^{}]*round-mode")
_NUMBER = re.compile(
    r"\\(?:num|SI|qty|numlist|numrange|SIlist|SIrange|qtylist|qtyrange)\s*[\[{]"
)
_TABLE = re.compile(r"\\begin\{(?:tabular[xy]?\*?|longtable|array)\}")


def _s_column(text: str) -> bool:
    """True when a table has a column of the kind ``S``."""
    for table in _TABLE.finditer(text):
        columns = text[table.end() : table.end() + 400].split("\\\\", 1)[0]
        depth, seen = 0, ""
        for letter in columns:
            depth += (letter in "{[") - (letter in "}]")
            seen += letter if depth == 1 else ""
            if depth == 0 and "{" in seen:
                if "S" in seen:
                    return True
                seen = ""
                if letter != "}":
                    break
            elif depth == 0 and letter not in "}] \n\t":
                break
    return False


def rounded_numbers(tex: str, project: Path) -> Optional[str]:
    """The warning for the flattened paper ``tex``; None when it is not due.

    Not for a paper that sets its rounding itself after the old line, nor for
    one that prints no number with these commands.
    """
    style = Path(project) / STYLE
    if not style.is_file():
        return None
    held = style.read_text(encoding="utf-8", errors="replace").splitlines()
    if OLD_LINE not in (line.strip() for line in held):
        return None
    lines = [_COMMENT.sub("", line) for line in tex.splitlines()]
    # The word count of the template sets its own rounding on its own line.
    lines = [line for line in lines if r"\begingroup\sisetup" not in line]
    chosen = [line.strip() for line in lines if _ROUND_MODE.search(line)]
    if chosen and chosen[-1] != OLD_LINE:
        return None
    text = "\n".join(lines)
    if not (_NUMBER.search(text) or _s_column(text)):
        return None
    return (
        f"WARN: {STYLE.as_posix()} is of an older writer: numbers in \\num, \\SI, \\qty "
        "and S columns are printed with three figures (12345 as 12 300). To print "
        "them as they are written: scitex-writer update-project --yes"
    )


__all__ = ["OLD_LINE", "rounded_numbers"]

# EOF
