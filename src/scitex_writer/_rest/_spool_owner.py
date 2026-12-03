#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_rest/_spool_owner.py

"""Who owns spool entries, so the compile workers can take every job over.

The workers run as their own uid (1000 in the sandbox image). A job directory
written by the web process belongs to the web process's uid; a worker of
another uid can then neither claim it (rename out of ``queued/``) nor write its
result, and the job would wait until it expired. Two ways to line them up:

* run the web process as the workers' uid (nothing to configure), or
* run it as root and set ``SCITEX_WRITER_COMPILE_SPOOL_OWNER=uid:gid``: every
  staged job is chowned to that owner before it is enqueued.

:func:`handover_owner` checks the live workers' uids (owners of their fresh
heartbeat files) and refuses, loudly, a job they could not take over.
Submitter side only: the worker file ``_pool.py`` stays stdlib-only.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

from . import _pool

SPOOL_OWNER_ENV = "SCITEX_WRITER_COMPILE_SPOOL_OWNER"


class SpoolOwnershipError(RuntimeError):
    """A job could not be handed to the workers; never enqueue it to hang."""


def spool_owner(value: str | None = None) -> tuple[int, int] | None:
    """``(uid, gid)`` from ``uid:gid`` (default: the env var), or None."""
    text = (os.environ.get(SPOOL_OWNER_ENV, "") if value is None else value).strip()
    if not text:
        return None
    uid, _, gid = text.partition(":")
    try:
        return int(uid), int(gid or uid)
    except ValueError:
        raise SpoolOwnershipError(
            f"{SPOOL_OWNER_ENV}={text!r} is not 'uid:gid'"
        ) from None


def worker_uids(spool: Path, pool: str, now: float | None = None) -> set:
    """uids of the live workers of ``pool`` (owners of fresh heartbeats)."""
    now = time.time() if now is None else now
    uids = set()
    for beat in (Path(spool) / pool).glob("worker-*.heartbeat"):
        try:
            info = beat.stat()
        except OSError:
            continue
        if now - info.st_mtime < _pool.HEARTBEAT_FRESH_SECONDS:
            uids.add(info.st_uid)
    return uids


def handover_owner(
    spool: Path, pool: str, euid: int | None = None
) -> tuple[int, int] | None:
    """The ``owner`` to pass to :func:`_pool.submit`, or raise.

    None when jobs need no chown (owner unset, or already this process).
    Raises :class:`SpoolOwnershipError` when the setting is malformed, when a
    non-root process is asked to chown, or when the live workers run as a uid
    the job would not belong to.
    """
    owner = spool_owner()
    euid = os.geteuid() if euid is None else euid
    if owner is not None and euid not in (0, owner[0]):
        raise SpoolOwnershipError(
            f"{SPOOL_OWNER_ENV} asks for uid {owner[0]}, but only root can chown "
            f"and this process runs as uid {euid}"
        )
    target = owner[0] if owner is not None else euid
    foreign = sorted(worker_uids(spool, pool) - {target})
    if foreign:
        raise SpoolOwnershipError(
            f"the {pool} compile workers run as uid {foreign[0]} but jobs would "
            f"be owned by uid {target}: run the web process as uid {foreign[0]}, "
            f"or as root with {SPOOL_OWNER_ENV}={foreign[0]}:<gid>"
        )
    if owner is None or (euid, os.getegid()) == owner:
        return None
    return owner


__all__ = [
    "SPOOL_OWNER_ENV",
    "SpoolOwnershipError",
    "handover_owner",
    "spool_owner",
    "worker_uids",
]

# EOF
