#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_git_run.py

"""The one way this package starts git in a person's project.

A comparison is always git's own (no external program, no conversion of the
text). On a server that works on its users' projects (:func:`on_a_server`), git
also works with the server's settings: :data:`SERVER_SETTINGS`, and no filter
that the project names. The settings travel in the environment, which git reads
last.

``scripts/shell/modules/confine.src`` does the same for the shell scripts
(``stxw_git``); a test keeps both lists equal.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Mapping, Optional, Sequence, Union

__all__ = ["SERVER_SETTINGS", "git_env", "on_a_server", "run_git"]

SERVER_SETTINGS: tuple[tuple[str, str], ...] = (
    ("safe.bareRepository", "explicit"),
    ("core.fsmonitor", "false"),
    ("core.hooksPath", "/dev/null"),
    ("core.sshCommand", "false"),
    ("core.askPass", ""),
    ("core.editor", "true"),
    ("core.pager", "cat"),
    ("log.showSignature", "false"),
    ("commit.gpgSign", "false"),
    ("tag.gpgSign", "false"),
    ("credential.helper", ""),
)

#: What a project may name for its files (``.gitattributes``).
_FILTERS = r"^filter\..*\.(clean|smudge|process|required)$"
#: Subcommands that compare or print files.
_COMPARE = frozenset({"diff", "log", "show"})
_OWN_COMPARISON = ("--no-ext-diff", "--no-textconv")


def _with(env: Mapping[str, str], settings) -> dict:
    """``env`` with ``settings`` after those it already carries."""
    out = dict(env)
    count = int(out.get("GIT_CONFIG_COUNT") or 0)
    for key, value in settings:
        out[f"GIT_CONFIG_KEY_{count}"] = key
        out[f"GIT_CONFIG_VALUE_{count}"] = value
        count += 1
    out["GIT_CONFIG_COUNT"] = str(count)
    return out


def on_a_server() -> bool:
    """Whether other people's projects are worked on: links are refused.

    The standalone editor refuses them too, but serves the person at this
    machine, whose own git settings and images count.
    """
    from .._compile._confine import library_link_taken, links_refused

    return links_refused() and not library_link_taken()


def git_env(cwd: Union[str, os.PathLike], git: str = "git") -> Optional[dict]:
    """The environment of git in ``cwd``; None (as it is) on a person's machine."""
    if not on_a_server():
        return None
    env = _with(os.environ, SERVER_SETTINGS)
    named = subprocess.run(
        [git, "config", "-z", "--name-only", "--get-regexp", _FILTERS],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    ).stdout.split("\0")
    return _with(
        env,
        [(key, "false" if key.endswith(".required") else "") for key in named if key],
    )


def run_git(
    args: Sequence[str], cwd: Union[str, os.PathLike, Path], *, git: str = "git", **more
) -> subprocess.CompletedProcess:
    """``git ARGS`` in ``cwd``; ``more`` as for :func:`subprocess.run`."""
    command = [git, args[0]]
    if args[0] in _COMPARE:
        command += _OWN_COMPARISON
    command += args[1:]
    return subprocess.run(command, cwd=str(cwd), env=git_env(cwd, git), **more)


# EOF
