#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_claim_clew.py

"""clew access for writer's claims — loud, never optional.

Split out of ``_claim_store.py``: how writer reaches scitex-clew (import,
store errors, which store, which project root) is one responsibility; what
it stores there is another. ``_claim_store`` re-exports the public names.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

#: ``ensure_workspace`` / ``create-project`` layout: <project>/.scitex/writer
_WORKSPACE_PARTS = (".scitex", "writer")


class ClewUnavailableError(RuntimeError):
    """scitex-clew cannot be imported or its store cannot be reached."""


def _clew():
    try:
        import scitex_clew
    except ImportError as exc:
        raise ClewUnavailableError(
            "scitex-writer claims are stored in scitex-clew, which is not "
            f"importable ({exc}). Install it (`pip install scitex-clew`, or "
            "`pip install scitex-writer[all]`). There is no local-JSON fallback: "
            "a claim not in the clew store cannot be traced to its source."
        ) from exc
    return scitex_clew


def _store_failure(exc: Exception) -> ClewUnavailableError:
    dsn_state = (
        "set"
        if os.environ.get("SCITEX_STORE_DSN")
        else "unset, so the per-user local store (~/.scitex/store/local) was used"
    )
    return ClewUnavailableError(
        f"scitex-clew claim store is unreachable ({type(exc).__name__}: {exc}). "
        f"SCITEX_STORE_DSN is {dsn_state}. Claims were NOT read or written; "
        "there is no local-JSON fallback."
    )


def claims_store_description() -> str:
    """Which store claims are written to, credential-free, for log lines.

    Resolved by ``scitex_dev.store.host_store`` exactly as clew resolves its
    claims store: ``SCITEX_STORE_DSN`` when set, otherwise the per-user local
    store — never a deployment's host (scitex-writer#516). Named in every
    write notice so a compile never writes to a store it did not name.
    """
    from scitex_dev.store import host_store

    return host_store(pkg="scitex_clew", name="claims").describe()


@contextmanager
def _clew_store() -> Iterator[Any]:
    """clew, with backend failures reported as :class:`ClewUnavailableError`.

    Every call made inside passes ``project_root=`` (see :func:`_clew_root`):
    clew scopes the claims, and its runtime export, to that project without a
    ``chdir``, so one process can serve many projects at once.
    """
    clew = _clew()
    try:
        yield clew
    except ClewUnavailableError:
        raise
    except (ValueError, TypeError):
        raise
    except Exception as exc:  # connection / store errors from the backend
        raise _store_failure(exc) from exc


def _clew_root(clew: Any, project_path: Path) -> str:
    """The clew project that owns this manuscript.

    Resolved by clew's own rule (active session, ``$SCITEX_SESSION_PROJECT_ROOT``,
    git, project markers). For a workspace in the ``create-project`` layout,
    ``<project>/.scitex/writer``, the rule starts at ``<project>``: the
    workspace is a template clone with its own ``.git`` and ``pyproject.toml``,
    so starting inside it would scope the claims to the template instead of
    to the study whose runs produced their sources. A standalone writer
    project starts at itself. Either way the working directory is untouched.
    """
    start = project_path
    if project_path.parts[-2:] == _WORKSPACE_PARTS:
        start = project_path.parent.parent
    return clew.project_root_info(start=start)["project_root"]


__all__ = [
    "ClewUnavailableError",
    "claims_store_description",
]

# EOF
