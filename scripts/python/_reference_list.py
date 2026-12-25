#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: ./scripts/python/_reference_list.py
r"""Is every cited reference in the list this compile printed?

Tectonic ended as a success with an empty reference list, and nothing said so:
the engine is quiet, and the gate read only what the engine showed. What LaTeX
itself wrote down is read here, so it holds for every engine and class: the
``.aux`` of the last pass names each citation (``\citation``) and each reference
it printed (``\bibcite``), whether BibTeX made the list or the author wrote it.
"""

import re
from pathlib import Path
from typing import List, Optional, Tuple

_CITED = re.compile(r"\\citation\s*\{([^}]*)\}")
_PRINTED = re.compile(r"\\bibcite\s*\{([^}]*)\}")
_PARTS = re.compile(r"\\@input\s*\{([^}]*)\}")
# biblatex: the citations in the .aux, the list in the .bbl.
_CITED_BIBLATEX = re.compile(r"\\abx@aux@cite\s*(?:\{\d+\})?\s*\{([^}]*)\}")
_PRINTED_BIBLATEX = re.compile(r"\\entry\s*\{([^}]*)\}")
_UNDEFINED = re.compile(r"Citation [`']([^']+)'[^\n]*?undefined")
# Settings some styles pass to BibTeX as a citation (REVTeX, IEEEtran).
_SETTING = re.compile(r"^(REVTEX|apsrev|apsrmp|aip).*Control$|:BSTcontrol$")


def references_not_printed(
    aux: str, bbl: str = "", log: str = ""
) -> Tuple[int, List[str]]:
    r"""(how many references the text cites, the keys that are not printed).

    ``aux`` and ``log`` are of the last pass: a citation the log calls undefined
    is a [?], also when the list is complete. ``bbl`` is read for biblatex.
    A text that has no reference list of any kind asks for none: a letter may
    cite without printing one.
    """
    biblatex = "\\abx@aux" in aux
    printed = _PRINTED.findall(aux) + (_PRINTED_BIBLATEX.findall(bbl) if biblatex else [])
    if not printed and not biblatex and "\\bibdata" not in aux:
        return 0, []
    listed = {key.strip().lower() for key in printed}
    cited = _CITED.findall(aux) + _CITED_BIBLATEX.findall(aux)
    asked = {key.strip() for group in cited for key in group.split(",")} - {""}
    asked = {key for key in asked if not _SETTING.search(key)}
    # LaTeX breaks the lines of its log after 79 characters.
    undefined = set(_UNDEFINED.findall(re.sub(r"(?m)^(.{79})\n", r"\1", log)))
    missing = [
        key
        for key in sorted(asked)
        if not listed or key in undefined or (key != "*" and key.lower() not in listed)
    ]
    return len(asked), missing


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def check_reference_list(raw_tex: Optional[str], tex_log: Optional[str]):
    """(is no reference printed, message); None when there is nothing to say."""
    if not raw_tex or not tex_log or "\\nobibliography" in raw_tex:
        return None  # \nobibliography: the list is left out on purpose
    log = Path(tex_log)
    aux = _read(log.with_suffix(".aux"))
    aux += "".join(_read(log.parent / part) for part in _PARTS.findall(aux))
    asked, missing = references_not_printed(
        aux, _read(log.with_suffix(".bbl")), _read(log)
    )
    if not missing:
        return None
    shown = ", ".join(missing[:25]) + (" ..." if len(missing) > 25 else "")
    if len(missing) == asked:
        return True, (
            f"the PDF prints none of its {asked} cited reference(s): the reference "
            f"list is empty, or every citation is a [?] ({shown})"
        )
    return False, (
        f"{len(missing)} of {asked} cited references are not printed, there is a "
        f"[?] in the text: {shown}"
    )


__all__ = ["check_reference_list", "references_not_printed"]

# EOF
