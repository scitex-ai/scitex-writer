#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_claim_supports.py

"""The ``supports`` argument of a writer claim, checked for shape only.

Writer passes the entries to scitex-clew unchanged (claim ids,
``cite:<key>``, ``file:<path>``): clew owns what they mean, and refuses a
text claim as a support, self-support and a cycle. Here only the shape is
checked, so a caller's typo (a bare string instead of a list) is reported
as such instead of being split into characters.
"""

from typing import Iterable, List, Optional, Union


def normalize_supports(
    supports: Optional[Union[str, Iterable[str]]],
) -> List[str]:
    """``supports`` as a list of stripped, non-empty strings, each once.

    A single string is one entry, or several separated by commas
    (``"auc,cite:Smith2020"``), as written in ``\\sclaim``.

    Raises
    ------
    TypeError
        An entry is not a string.
    """
    if supports is None:
        return []
    if isinstance(supports, str):
        supports = supports.split(",")
    entries: List[str] = []
    for entry in supports:
        if not isinstance(entry, str):
            raise TypeError(
                f"supports entries must be strings (claim ids, cite:<key> or "
                f"file:<path>), got {type(entry).__name__}: {entry!r}"
            )
        if entry.strip():
            entries.append(entry.strip())
    return list(dict.fromkeys(entries))


__all__ = ["normalize_supports"]

# EOF
