#!/usr/bin/env python3
# File: src/scitex_writer/rounding/__init__.py

r"""Which numbers of a paper the PDF shows differently from the text.

From 1.0.0 to 2.61 the template held ``\sisetup{round-mode=figures,
round-precision=3}``: every number of ``\num``, ``\SI``, ``\qty`` and their
relatives and of ``S`` columns was printed with three figures. A project keeps
its own ``packages.tex``, so its author has to know which numbers that hit,
also in a paper that is already sent::

    from scitex_writer import rounding

    report = rounding.printed_numbers("./my-paper")
    report["value_changed"]   # True: at least one number has another value
    report["zeros_added"]     # True: 5 is printed as 5.00
    report["changed"][0]      # {"file": "01_manuscript/contents/results.tex",
                              #  "line": 12, "written": "12345",
                              #  "printed": "12 300", "command": "\\num"}

Only reads, starts no program, needs no LaTeX, and follows no link out of the
project. Standard library only: the compile loads this folder by its path.

Writers 2.0.0 to 2.63.0 also rounded the numbers of a table made from a CSV, to
three decimal places. A new compile prints them as they are written; the report
names them (``cells_changed``) because a paper that is sent still shows them.
"""

import json
from pathlib import Path
from typing import Iterable, Optional, Union

from ._reader import NOT_READ, OLD_LINE, Reader
from ._table import rounded_in

DOCUMENTS = {
    "manuscript": "01_manuscript",
    "supplementary": "02_supplementary",
    "revision": "03_revision",
}

_COMMA = "siunitx reads the comma as a decimal point. Write {right}."


def _workspace(project: Path) -> tuple[Path, Path]:
    """The folder of the documents, and the folder no link may leave."""
    project = project.resolve()
    inner = project / ".scitex" / "writer"
    own = project / "01_manuscript" / "base.tex", project / "config/config_manuscript.yaml"
    if (inner / "00_shared").is_dir() and not any(path.is_file() for path in own):
        return inner.resolve(), project
    if project.parts[-2:] == (".scitex", "writer"):
        return project, project.parents[1]
    return project, project


def _comma_remark(entry: dict) -> str:
    right = entry["written"].replace(",", "")
    if entry["command"] != "S":
        right = f"{entry['command']}{{{right}}}"
    return _COMMA.format(right=right)


def printed_numbers(
    project_dir: Union[str, Path], documents: Optional[Iterable[str]] = None
) -> dict:
    r"""The author's numbers that are printed differently from the text.

    Parameters
    ----------
    project_dir : str or Path
        The project, or its writer folder (``.scitex/writer``).
    documents : iterable of str, optional
        Of ``manuscript``, ``supplementary``, ``revision``; default all.

    Returns
    -------
    dict
        ``value_changed``, ``zeros_added``, ``comma_misread`` : the plain
        yes or no for each list below.

        ``changed`` : another value is printed because of the template's line
        (12345 as 12 300). An entry has ``file``, ``line``, ``written``,
        ``printed``, ``command``, and ``remark`` where there is more to say.

        ``zeros`` : the same value with other zeros (5 as 5.00).

        ``commas`` : numbers such as 1,234, which siunitx reads as 1.234,
        whatever the rounding. Not listed when the paper sets how a comma is
        read or printed, or has a number that can only be a decimal comma
        (0,123 or 1,23). ``printed`` is None when siunitx refuses the number.

        ``relying`` : places where the author set either the kind of rounding
        or the number of figures, and the template's line sets the other.

        ``unread`` : arguments this function cannot read as a number.

        ``old_line_in`` : the files that hold the template's line.

        ``documents`` : the documents that were read. Without one, no answer
        above means anything: the folder is no project, or one of a writer
        before 2.0, which had other folders.

        ``cells_changed`` : cells of a table from a CSV that writers 2.0.0 to
        2.63.0 printed with another value (0.04996 as 0.05), ``cells_zeros`` :
        with other zeros (0.5 as 0.50). Not in a PDF this version makes.

        ``compiled_before`` : whether such a writer is known to have
        compiled this paper here, so that a PDF with these cells existed.

        ``own_rounding`` : where a ``\\sisetup`` of the author switches
        rounding on.

    Numbers rounded by the author's own setting are not listed. The line of
    the template counts as the template's only in ``packages.tex``; the same
    line moved to another file is the author's own setting.
    """
    return _report(_read(project_dir, documents))


def _read(project_dir, documents) -> Reader:
    root, inside = _workspace(Path(project_dir))
    reader = Reader(root, inside)
    for name in documents or DOCUMENTS:
        reader.document(DOCUMENTS[name])
    return reader


def _compiled_before(reader: Reader) -> bool:
    """Did a writer up to 2.63.0 compile here? Only later ones note their version."""
    store = reader.root / ".scitex" / "writer"
    for folder in (store / "runtime" / "builds", store / "builds"):
        held = reader.file(folder / "builds.json")
        try:
            builds = json.loads(held.read_bytes())["builds"] if held else []
            if any("writer" not in build for build in builds):
                return True
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return False


def _report(reader: Reader) -> dict:
    commas = [] if reader.decimal_commas else reader.thousands
    misread = {(e["file"], e["line"], e["written"]) for e in commas}
    for entry in commas:
        entry["remark"] = _comma_remark(entry)
    changed, zeros = [], []
    for entry in reader.numbers:
        if entry.pop("changed"):
            if (entry["file"], entry["line"], entry["written"]) in misread:
                entry["remark"] = _comma_remark(entry)
            changed.append(entry)
        else:
            zeros.append(entry)
    cells: dict[bool, list] = {True: [], False: []}
    for entry in reader.cells:
        cells[entry.pop("changed")].append(entry)
    return {
        "value_changed": bool(changed),
        "zeros_added": bool(zeros),
        "comma_misread": bool(commas),
        "changed": changed,
        "zeros": zeros,
        "commas": commas,
        "cells_changed": cells[True],
        "cells_zeros": cells[False],
        "compiled_before": _compiled_before(reader),
        "relying": reader.relying,
        "unread": reader.unread,
        "old_line_in": reader.old_line,
        "documents": reader.documents,
        "own_rounding": reader.own_rounding,
    }


def count_numbers(
    project_dir: Union[str, Path], documents: Optional[Iterable[str]] = None
) -> dict[str, int]:
    """How many numbers :func:`printed_numbers` lists, and nothing else.

    For a service that may not see the papers it checks: the result holds
    integers under fixed names, never a file name, a number or a text of the
    project. Nothing is raised or printed either; ``failed`` is 1 when the
    check broke off, and then the other counts are 0 and mean nothing.

    Returns
    -------
    dict
        ``values_changed``, ``commas_misread``, ``zeros_added``,
        ``cells_changed``, ``cells_zeros``, ``numbers_not_read``, ``documents_read``, ``files_read``, ``failed``,
        and for each reason a file was not read ``files_missing``,
        ``files_outside`` (a link out of the project), ``files_too_large``,
        ``files_too_many``, ``files_no_access``, ``files_not_utf8`` (read, but
        with characters lost).

    Numbers rounded by the author's own setting are not counted, also when it
    is the template's line moved out of ``packages.tex``.
    """
    counts = dict.fromkeys(_COUNTS, 0)
    try:
        reader = _read(project_dir, documents)
        report = _report(reader)
        found = {name: len(report[key]) for name, key in _LISTS.items()}
        found["files_read"] = reader.files_read
        found |= {f"files_{kind}": len(reader.not_read[kind]) for kind in NOT_READ}
    except Exception:  # noqa: BLE001 - its text could name a file of the author
        return {**counts, "failed": 1}
    return {**counts, **found}


_LISTS = {
    "values_changed": "changed",
    "commas_misread": "commas",
    "zeros_added": "zeros",
    "cells_changed": "cells_changed",
    "cells_zeros": "cells_zeros",
    "numbers_not_read": "unread",
    "documents_read": "documents",
}
_COUNTS = (*_LISTS, "files_read", *(f"files_{kind}" for kind in NOT_READ), "failed")


def value_changed(project_dir: Union[str, Path]) -> bool:
    """Does the PDF show another value for a number of the author?"""
    return printed_numbers(project_dir)["value_changed"]


def zeros_added(project_dir: Union[str, Path]) -> bool:
    """Does the PDF show more (or fewer) zeros than the author wrote?"""
    return printed_numbers(project_dir)["zeros_added"]


def as_lines(
    report: dict, most: Optional[int] = None, most_zeros: Optional[int] = None
) -> list[str]:
    """The report for a person; ``most`` entries of a list, then the count."""

    def listed(entries, sentence, most=most):
        shown = entries if most is None else entries[:most]
        lines = [f"  {e['file']}:{e['line']}  {sentence(e)}" for e in shown]
        if len(entries) > len(shown):
            lines.append(f"  and {len(entries) - len(shown)} more")
        return lines

    def is_printed(entry):
        remark = f" ({entry['remark']})" if entry.get("remark") else ""
        return f"{entry['written']} is printed as {entry['printed']}{remark}"

    def misread(entry):
        if entry["printed"] is None:
            start = f"{entry['written']} stops LaTeX"
        else:
            start = f"{entry['written']} is printed as {entry['printed']}"
        return f"{start}: {entry['remark']}"

    if not report["documents"]:
        return ["Nothing was checked: there is no 01_manuscript/base.tex here."]
    lines = []
    if report["changed"]:
        lines.append(
            f"{len(report['changed'])} number(s) are printed with another value:"
        )
        lines += listed(report["changed"], is_printed)
    if report["zeros"]:
        lines.append(f"{len(report['zeros'])} number(s) are printed with other zeros:")
        lines += listed(report["zeros"], is_printed, most_zeros or most)
    named = {(e["file"], e["line"], e["written"]) for e in report["changed"]}
    commas = [
        e for e in report["commas"] if (e["file"], e["line"], e["written"]) not in named
    ]
    if commas:
        lines.append(f"{len(commas)} number(s) with a comma are misread:")
        lines += listed(commas, misread)
    if report["unread"]:
        lines.append(f"{len(report['unread'])} number(s) could not be checked:")
        lines += listed(report["unread"], lambda e: e["written"])
    if report["own_rounding"]:
        lines.append("Rounding is switched on by your own setting; not checked:")
        lines += listed(report["own_rounding"], lambda e: e["written"])
    return lines


def cell_lines(report: dict) -> list[str]:
    """The table cells of the report, for a person."""
    cells, zeros = report["cells_changed"], len(report["cells_zeros"])
    if not cells:
        return []
    before = report["compiled_before"]
    have, printed = ("have", "was") if before else ("would have", "would have been")
    lines = [
        f"{len(cells)} table cell(s) {have} another value in a PDF made with writer "
        "2.0.0 to 2.63.0:"
    ]
    lines += [
        f"  {e['file']}:{e['line']}  {e['written']} {printed} printed as {e['printed']}"
        for e in cells
    ]
    if zeros:
        lines.append(f"  and {zeros} more {'had' if before else 'with'} only other zeros")
    now = "This version prints a table as its CSV is written"
    if before:
        lines.append(f"{now}: compile again.")
    else:
        lines.append(f"{now}. No compile with such a writer is known in this folder.")
    return lines


__all__ = [
    "DOCUMENTS",
    "OLD_LINE",
    "as_lines",
    "cell_lines",
    "count_numbers",
    "printed_numbers",
    "rounded_in",
    "value_changed",
    "zeros_added",
]

# EOF
