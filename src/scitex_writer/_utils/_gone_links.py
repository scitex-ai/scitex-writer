#!/usr/bin/env python3
# File: src/scitex_writer/_utils/_gone_links.py

"""Links in ``caption_and_media`` whose file is gone or cannot be read.

A table or figure made by the project's ``scripts/`` is linked, not copied. When
that file is gone (output cleared, a clone without it, ``scripts/`` moved away)
the steps of a compile skip the link like a file that never was, or print a grey
picture. So a compile asks here first, and stops.
"""

import os
from pathlib import Path
from typing import Iterable, List, Optional

TABLES = "tables"
FIGURES = "figures"

#: What a table or figure can be made of; the caption is the ``.tex``.
ENDINGS = {
    TABLES: frozenset({".csv", ".xlsx", ".xls", ".tex"}),
    FIGURES: frozenset(
        ".png .jpg .jpeg .tif .tiff .pdf .svg .eps .gif .pptx .mmd .tex".split()
    ),
}
CAPTIONS = frozenset({".tex"})

WHAT_TO_DO = (
    "Make the file again with your script, put a copy of it in the place of the "
    "link, or remove the link when you no longer need it"
)
_SHOWN = 5


class LinkedFileGone(RuntimeError):
    """A table or figure of this document is a link to a file that is not there."""


def fault(path: Path) -> Optional[str]:
    """What is wrong with the file ``path`` leads to; ``None`` when it opens."""
    try:
        if path.is_dir():
            return "that is a folder"
        os.close(os.open(path, os.O_RDONLY | os.O_NONBLOCK))
    except (FileNotFoundError, NotADirectoryError):
        return "that file is gone"
    except OSError as why:
        return f"that file cannot be read ({why.strerror})"
    return None


def gone_links(folder: Path, endings: Iterable[str]) -> List[Path]:
    """The links directly in ``folder`` that lead to no readable file."""
    if not folder.is_dir():
        return []
    return sorted(
        path
        for path in folder.iterdir()
        if path.is_symlink() and path.suffix.lower() in endings and fault(path)
    )


def problem(link: Path, kind: str, workspace: Path) -> str:
    """Which link it is, where it points, and what is wrong there."""
    from .._compile._project_images import project_of

    what = kind[:-1].capitalize()
    if link.suffix.lower() in CAPTIONS:
        what = f"Caption of the {kind[:-1]}"
    real = Path(os.path.realpath(link))
    top = workspace.resolve()
    project = project_of(top) or top
    target = real.relative_to(project) if real.is_relative_to(project) else real
    shown = link.relative_to(workspace) if link.is_relative_to(workspace) else link
    return f"{what} {shown} is a link to {target}, and {fault(link)}"


def refuse_gone_links(
    folder: Path, kind: str, workspace: Path, endings: Optional[Iterable[str]] = None
) -> None:
    """Raise :class:`LinkedFileGone` when a numbered table or figure is one.

    Only what has a number can be printed, so only that stops a compile.
    """
    gone = [
        link
        for link in gone_links(folder, ENDINGS[kind] if endings is None else endings)
        if link.name[0].isdigit()
    ]
    if gone:
        named = "; ".join(problem(link, kind, workspace) for link in gone[:_SHOWN])
        more = f" (and {len(gone) - _SHOWN} more)" if len(gone) > _SHOWN else ""
        raise LinkedFileGone(f"{named}{more}. {WHAT_TO_DO}.")


def gone_in_document(
    workspace: Path, doc_dir: str, no_figs: bool = False, no_tables: bool = False
) -> Optional[str]:
    """The same for a whole document, before its files are copied elsewhere.

    The copy leaves such a link out, so the steps there would not see it.
    """
    found = []
    for kind, skipped in ((TABLES, no_tables), (FIGURES, no_figs)):
        if skipped and kind == TABLES:
            continue
        folder = workspace / doc_dir / "contents" / kind / "caption_and_media"
        try:
            refuse_gone_links(folder, kind, workspace, CAPTIONS if skipped else None)
        except LinkedFileGone as gone:
            found.append(str(gone))
    return "\n".join(f"Error: {text}" for text in found) or None


__all__ = [
    "CAPTIONS",
    "ENDINGS",
    "FIGURES",
    "TABLES",
    "WHAT_TO_DO",
    "LinkedFileGone",
    "fault",
    "gone_in_document",
    "gone_links",
    "problem",
    "refuse_gone_links",
]

# EOF
