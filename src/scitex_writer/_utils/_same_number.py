#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_same_number.py

"""Two figures or tables whose file names begin with the same number."""


def same_number_warnings(kind: str, macro: str, by_number: dict) -> list:
    """One sentence for each number that several ``kind`` have (number -> names)."""
    return [
        f"{len(names)} {kind} have the number {number}: {', '.join(names)}. "
        f"\\{macro}{{{number}}} prints all of them. Give each its own number in the "
        f"file name."
        for number, names in sorted(by_number.items())
        if len(names) > 1
    ]


__all__ = ["same_number_warnings"]

# EOF
