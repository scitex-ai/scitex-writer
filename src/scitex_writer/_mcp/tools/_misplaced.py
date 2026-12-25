#!/usr/bin/env python3
# File: src/scitex_writer/_mcp/tools/_misplaced.py

"""An agent hears of files that lie beside the writer folder.

On the command line the note goes to the terminal. An agent sees only the answer
of its tool, so the first answer about such a project carries the note.
"""

import functools
import inspect

from ...workspace_layout import misplaced_notice

_told: set = set()


def _with_notice(answer, project):
    if not isinstance(answer, dict) or not isinstance(project, str) or project in _told:
        return answer
    _told.add(project)
    notice = misplaced_notice(project)
    if not notice:
        return answer
    return {**answer, "notices": [*(answer.get("notices") or []), notice]}


class TellsMisplaced:
    """The server ``mcp``, whose tools with a ``project_dir`` add the note."""

    def __init__(self, mcp):
        self._mcp = mcp

    def __getattr__(self, name):
        return getattr(self._mcp, name)

    def tool(self, *args, **kwargs):
        register = self._mcp.tool(*args, **kwargs)

        def decorate(fn):
            signature = inspect.signature(fn)
            if "project_dir" not in signature.parameters:
                return register(fn)

            def project(a, k):
                return signature.bind(*a, **k).arguments.get("project_dir")

            if inspect.iscoroutinefunction(fn):

                @functools.wraps(fn)
                async def told(*a, **k):
                    return _with_notice(await fn(*a, **k), project(a, k))

            else:

                @functools.wraps(fn)
                def told(*a, **k):
                    return _with_notice(fn(*a, **k), project(a, k))

            return register(told)

        return decorate


# EOF
