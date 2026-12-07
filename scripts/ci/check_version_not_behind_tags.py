#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: scripts/ci/check_version_not_behind_tags.py

"""Fail when pyproject's version is older than the newest release tag.

Releases bump ``pyproject.toml`` on the release branch that merges into
``main``; nothing carried the bump back to ``develop``. By 2.51.9, develop
still said 2.45.3, so an editable install reported a version six releases
old, and anything that keyed on it (the template tag a new project clones)
picked the wrong release.

Run in a checkout that has the tags (``fetch-depth: 0``). Exits 0 when the
version is at least the newest ``vX.Y.Z`` tag, 1 when it is behind, and 2
when the checkout has no release tags at all (a shallow clone would
otherwise pass by having nothing to compare with).

Usage: check_version_not_behind_tags.py [repo_dir]
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import tomllib

_TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)")


def parse_version(text: str) -> tuple[int, int, int] | None:
    """``"2.51.9"`` -> ``(2, 51, 9)``; ``None`` for anything else.

    Examples
    --------
    >>> parse_version("2.51.10")
    (2, 51, 10)
    >>> parse_version("2.52.0.dev1") is None
    True
    """
    match = _VERSION.fullmatch(text.strip())
    return tuple(int(p) for p in match.groups()) if match else None


def newest_tag(tags: list[str]) -> tuple[int, int, int] | None:
    """The newest ``vX.Y.Z`` among ``tags`` (others ignored), or ``None``.

    Examples
    --------
    >>> newest_tag(["v2.9.0", "v2.10.1", "snapshot/x", "v2.10.0"])
    (2, 10, 1)
    """
    found = [
        tuple(int(p) for p in m.groups()) for t in tags if (m := _TAG.fullmatch(t))
    ]
    return max(found) if found else None


def check(version: str, tags: list[str]) -> tuple[int, str]:
    """(exit code, message) for ``version`` against ``tags``."""
    newest = newest_tag(tags)
    if newest is None:
        return 2, "no vX.Y.Z tags in this checkout; fetch them (fetch-depth: 0)"
    current = parse_version(version)
    shown = ".".join(map(str, newest))
    if current is None:
        return 1, f"pyproject version {version!r} is not X.Y.Z"
    if current < newest:
        return 1, (
            f"pyproject version {version} is behind the newest release v{shown}. "
            "Merge main back into develop after a release (or bump pyproject "
            f"to {shown})."
        )
    return 0, f"pyproject version {version} >= newest release v{shown}"


def main(argv) -> int:
    repo = Path(argv[1] if len(argv) > 1 else ".")
    version = tomllib.loads((repo / "pyproject.toml").read_text())["project"]["version"]
    tags = subprocess.run(
        ["git", "-C", str(repo), "tag", "--list", "v*"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    code, message = check(version, tags)
    print(message, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))

# EOF
