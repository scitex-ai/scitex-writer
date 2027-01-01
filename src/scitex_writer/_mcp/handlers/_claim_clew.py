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
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator, Optional

#: ``ensure_workspace`` / ``create-project`` layout: <project>/.scitex/writer
_WORKSPACE_PARTS = (".scitex", "writer")


class ClewUnavailableError(RuntimeError):
    """scitex-clew cannot be imported or its store cannot be reached."""


@dataclass(frozen=True)
class ClaimsStore:
    """The claim store a HOST hands to a compile (public, versioned contract).

    A server that compiles many users' manuscripts in one process (the SciTeX
    Hub editor) owns one private store per project. It passes that store here
    instead of through the process environment, so concurrent compiles never
    share one: ``scitex_writer.compile.manuscript(..., claims_store=...)``.

    ``dsn`` and ``project_scope`` are the host's store for this project (for
    the Hub: ``scitex_sdk.host.store_access(request, project_id)``). An EMPTY
    instance, :meth:`none`, says "this host has no claim store for this
    project": the compile still builds the PDF, with every ``\\vclaim``
    printed as ``[claim:<id>]`` (no value, never a stale one), and claim
    writes are refused with a message saying so. Nothing falls back to the
    environment's store.

    Not passing ``claims_store`` at all (the CLI, MCP and scripts) keeps the
    environment-resolved store, unchanged.
    """

    dsn: str = field(default="", repr=False)
    project_scope: str = ""

    @classmethod
    def none(cls) -> "ClaimsStore":
        """The host has no claim store for this project."""
        return cls()

    @property
    def available(self) -> bool:
        return bool(self.dsn and self.project_scope)


#: User-facing refusal when the host has no claim store for the project.
NO_CLAIMS_STORE_MESSAGE = (
    "This manuscript has registered claims (00_shared/claims.json), but no "
    "claim store is configured for this project on this server, so its claims "
    "cannot be rendered. The PDF was not built, so no outdated claim values "
    "were shipped. Please ask the server administrator to enable the claim "
    "store for this project."
)


class ClaimsStoreUnavailableError(RuntimeError):
    """The host passed :meth:`ClaimsStore.none` for a manuscript with claims."""

    def __init__(self, message: str = NO_CLAIMS_STORE_MESSAGE) -> None:
        super().__init__(message)


#: Child-process contract (engine subprocesses: compile.sh and every python
#: step it runs, including the ``clew`` CLI). Context variables do not cross a
#: process boundary, so the compile hands the SAME store to its subprocesses
#: through THEIR OWN environment (a per-call dict, never this process's
#: ``os.environ``), using clew's documented selectors:
#:
#: * host store  -> ``SCITEX_STORE_DSN`` = the project's DSN and
#:   ``SCITEX_CLEW_PROJECT`` = its scope;
#: * no store    -> both REMOVED, so nothing falls back to the server's own
#:   store, and ``SCITEX_WRITER_CLAIMS_STORE=unavailable`` tells writer's
#:   checks to report the no-store state instead of contacting any store.
CLAIMS_STORE_STATE_ENV = "SCITEX_WRITER_CLAIMS_STORE"


def claims_store_engine_env(claims_store: Optional[ClaimsStore]) -> dict:
    """Environment overrides for the engine subprocess of one compile.

    Values of ``None`` mean "remove from the child's environment". Empty for
    ``claims_store=None`` (CLI, MCP, scripts): the child inherits as before.
    """
    if claims_store is None:
        return {}
    if claims_store.available:
        return {
            "SCITEX_STORE_DSN": claims_store.dsn,
            "SCITEX_CLEW_PROJECT": claims_store.project_scope,
            CLAIMS_STORE_STATE_ENV: "host",
        }
    return {
        "SCITEX_STORE_DSN": None,
        "SCITEX_CLEW_PROJECT": None,
        CLAIMS_STORE_STATE_ENV: "unavailable",
    }


#: True inside :func:`claims_store_scope` with a host store (for messages).
_HOST_STORE: ContextVar[bool] = ContextVar("writer_host_claims_store", default=False)

#: The host's store for the block (:func:`claims_store_scope`), or None.
_ACTIVE: ContextVar[Optional[ClaimsStore]] = ContextVar(
    "writer_active_claims_store", default=None
)


def active_claims_store() -> Optional[ClaimsStore]:
    """The store an enclosing :func:`claims_store_scope` set, or None."""
    return _ACTIVE.get()


def host_declared_no_store() -> bool:
    """True when the host said this project has no claim store.

    In-process through :meth:`ClaimsStore.none` (:func:`claims_store_scope`),
    or in an engine subprocess through ``SCITEX_WRITER_CLAIMS_STORE=unavailable``
    (:func:`claims_store_engine_env`).
    """
    active = _ACTIVE.get()
    if active is not None:
        return not active.available
    return os.environ.get(CLAIMS_STORE_STATE_ENV, "").strip().lower() == "unavailable"


def claims_store_configured() -> bool:
    """True when a claim store was NAMED: a host's store or ``SCITEX_STORE_DSN``.

    Without one, clew uses the per-user local store, which a host may not be
    able to create (no PostgreSQL binaries in a compile sandbox, a fresh
    machine). Failing to reach THAT store means "this host has no store";
    failing to reach a named one is an error the user must see.
    """
    active = _ACTIVE.get()
    if active is not None:
        return active.available
    return bool(os.environ.get("SCITEX_STORE_DSN", "").strip())


def host_gave_store() -> bool:
    """True when a HOST handed over this project's store (its web editor).

    In-process through :func:`claims_store_scope`, or in an engine subprocess
    through ``SCITEX_WRITER_CLAIMS_STORE=host`` (:func:`claims_store_engine_env`).
    """
    active = _ACTIVE.get()
    if active is not None:
        return active.available
    return os.environ.get(CLAIMS_STORE_STATE_ENV, "").strip().lower() == "host"


@contextmanager
def claims_store_scope(claims_store: Optional[ClaimsStore]) -> Iterator[None]:
    """Run every writer claim operation in the block against a host's store.

    For a host that calls writer WITHOUT a ``claims_store=`` parameter, such as
    an MCP tool or any API that takes only ``project_dir``. Inside the block:

    * a store with ``dsn`` + ``project_scope``: every clew call uses it
      (``scitex_clew.project_store``), and so do the compiles and their engine
      subprocesses (``scitex_writer.compile.*`` use this store when they are
      not given one);
    * :meth:`ClaimsStore.none`: claim reads and writes REFUSE with the
      no-store message; compiles render no claim values (each ``\\vclaim``
      prints ``[claim:<id>]``) and still build the PDF. Nothing falls back
      to the process environment's store.

    ``None`` is a no-op. Context-local: enter it in the thread (or task) that
    does the work; the process environment is never touched.
    """
    if claims_store is None:
        yield
        return
    active = _ACTIVE.set(claims_store)
    try:
        if not claims_store.available:
            yield
            return
        clew = _clew()
        token = _HOST_STORE.set(True)
        try:
            with clew.project_store(
                claims_store.dsn, project_scope=claims_store.project_scope
            ):
                yield
        finally:
            _HOST_STORE.reset(token)
    finally:
        _ACTIVE.reset(active)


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
    if _HOST_STORE.get():
        return ClewUnavailableError(
            "The claim store this server provides for the project is "
            f"unreachable ({type(exc).__name__}). Claims were NOT read or "
            "written and the PDF was not built; please ask the server "
            "administrator to check the project's claim store."
        )
    dsn_state = (
        "set"
        if os.environ.get("SCITEX_STORE_DSN")
        else "unset, so the per-user local store (~/.scitex/store/local) was used"
    )
    return ClewUnavailableError(
        f"scitex-clew claim store is unreachable ({type(exc).__name__}: {exc}). "
        f"SCITEX_STORE_DSN is {dsn_state}. Claims were NOT read or written; "
        "there is no local-JSON fallback.\n"
        "fix: repair or provision that store (`scitex-clew` reports how), or, "
        "to build the PDF now WITHOUT claim values (each \\vclaim prints "
        f"[claim:<id>]), set {CLAIMS_STORE_STATE_ENV}=unavailable for this "
        "compile."
    )


def claims_store_description() -> str:
    """Which store claims are written to, credential-free, for log lines.

    Asked of clew itself (``scitex_clew.store_target``), so it names exactly
    the store clew writes to: a host's store inside :func:`claims_store_scope`,
    otherwise ``SCITEX_STORE_DSN`` when set, else the per-user local store --
    never a deployment's host (scitex-writer#516). Named in every write
    notice so a compile never writes to a store it did not name.
    """
    return _clew().store_target("claims").describe()


@contextmanager
def _clew_store() -> Iterator[Any]:
    """clew, with backend failures reported as :class:`ClewUnavailableError`.

    Every call made inside passes ``project_root=`` (see :func:`_clew_root`):
    clew scopes the claims, and its runtime export, to that project without a
    ``chdir``, so one process can serve many projects at once.
    """
    active = _ACTIVE.get()
    if active is not None and not active.available:
        # A host said there is no store for this project: never open one.
        raise ClaimsStoreUnavailableError(
            "No claim store is configured for this project on this server, so "
            "claims cannot be read or written. Please ask the server "
            "administrator to enable the claim store for this project."
        )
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
    "ClaimsStore",
    "CLAIMS_STORE_STATE_ENV",
    "ClaimsStoreUnavailableError",
    "ClewUnavailableError",
    "NO_CLAIMS_STORE_MESSAGE",
    "claims_store_configured",
    "claims_store_description",
    "active_claims_store",
    "host_declared_no_store",
    "claims_store_engine_env",
    "claims_store_scope",
    "host_gave_store",
]

# EOF
