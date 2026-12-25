#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_rounded_numbers.py

r"""Say at a compile which numbers the PDF shows differently from the text.

Until 2.61 the template rounded every number of ``\num``, ``\SI``, ``\qty`` and
of ``S`` columns to three figures. A project keeps its own ``packages.tex``, so
a new writer alone does not change that. The rule is the package's
(``scitex_writer/rounding``), loaded by its path as in ``_confine_rule.py``.
"""

import importlib.util
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _confine_rule import rule_file  # noqa: E402

_NAME = "_stxw_rounding"
_MOST = 10
_COMMAND = "scitex-writer check-printed-numbers"


def load():
    """The ``rounding`` package of scitex-writer (loaded once per process)."""
    if _NAME in sys.modules:
        return sys.modules[_NAME]
    folder = rule_file().parent.parent / "rounding"
    spec = importlib.util.spec_from_file_location(
        _NAME, folder / "__init__.py", submodule_search_locations=[str(folder)]
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[_NAME] = module
    spec.loader.exec_module(module)
    return module


def _write_all(lines: list, folder: Path) -> str:
    """Put the whole list beside the logs of the document; where it is."""
    target = folder / "logs" / "printed_numbers.txt"
    try:
        target.parent.mkdir(exist_ok=True)
        # A link in its place is not followed.
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(os.open(target, flags, 0o644), "w", encoding="utf-8") as file:
            file.write("\n".join(lines) + "\n")
    except OSError:
        return ""
    return target.relative_to(folder.parent).as_posix()


def notice(project: Path, folder: str) -> list[str]:
    """What to tell the author of the document in ``folder``, line by line."""
    try:
        return _notice(project, folder)
    except Exception as why:  # noqa: BLE001 - said below; the PDF is made anyway
        return [f"WARN: The numbers of this paper could not be checked: {why!r}"]


def _notice(project: Path, folder: str) -> list[str]:
    rounding = load()
    kinds = [kind for kind, name in rounding.DOCUMENTS.items() if name == folder]
    if not kinds:
        return []
    report = rounding.printed_numbers(project, kinds)
    changed, zeros, commas = (report[key] for key in ("changed", "zeros", "commas"))
    if not (changed or zeros or commas):
        return []
    repair = (
        f"{', '.join(report['old_line_in'])} is of an older writer and rounds to three "
        "figures. To print the numbers as they are written: "
        "scitex-writer update-project --yes"
    )
    if zeros and not (changed or commas):
        one = zeros[0]
        return [
            f"WARN: {len(zeros)} number(s) are printed with other zeros "
            f"({one['written']} as {one['printed']}): {repair}"
        ]
    lines = ["WARN: This PDF shows numbers differently from your text."]
    lines += [f"WARN: {line}" for line in rounding.as_lines(report, _MOST, 3)]
    if max(len(changed), len(commas)) > _MOST or len(zeros) > 3:
        where = _write_all(rounding.as_lines(report), Path(project) / folder)
        lines.append(
            f"WARN: All of them: {_COMMAND}" + (f", or {where}" if where else "")
        )
    if changed or zeros:
        lines.append(f"WARN: {repair}")
    return lines


__all__ = ["load", "notice"]

# EOF
