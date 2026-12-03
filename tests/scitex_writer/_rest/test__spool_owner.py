#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: src/scitex_writer/_rest/_spool_owner.py

"""Jobs are handed to the workers' uid, or refused loudly; never left to hang.

The heartbeat files here are owned by this process's real uid, so "workers of
another uid" is this process reporting a different ``euid``. The real two-uid
run (root web process, uid-1000 worker container) is documented in
``docs/05_DESIGN_PUBLIC_COMPILE_POOL.md``.
"""

from __future__ import annotations

import os

import pytest

from scitex_writer._rest import _pool, _spool_owner

from ._support import beat, bundle
from .test__handlers import _post

ENV = _spool_owner.SPOOL_OWNER_ENV
ME = (os.geteuid(), os.getegid())
NOT_ROOT = pytest.mark.skipif(ME[0] == 0, reason="root may chown to any uid")


@pytest.fixture
def no_owner():
    """The owner setting unset for the test, restored afterwards."""
    saved = os.environ.pop(ENV, None)
    yield
    if saved is not None:
        os.environ[ENV] = saved


@pytest.fixture
def foreign_owner():
    """The owner set to a uid this (non-root) process cannot chown to."""
    saved = os.environ.get(ENV)
    os.environ[ENV] = f"{ME[0] + 1}:{ME[1]}"
    yield
    if saved is None:
        os.environ.pop(ENV, None)
    else:
        os.environ[ENV] = saved


@pytest.mark.parametrize(
    "text,expected",
    [("1000:1000", (1000, 1000)), ("1000", (1000, 1000)), (" ", None), ("", None)],
)
def test_the_owner_setting_parses_uid_and_gid(text, expected):
    # Arrange
    # Act
    owner = _spool_owner.spool_owner(text)
    # Assert
    assert owner == expected


def test_a_malformed_owner_setting_is_refused():
    # Arrange
    text = "worker:staff"
    # Act
    # Assert
    with pytest.raises(_spool_owner.SpoolOwnershipError, match="uid:gid"):
        _spool_owner.spool_owner(text)


def test_workers_of_our_own_uid_need_no_handover(spool, no_owner):
    # Arrange
    beat(spool)
    # Act
    owner = _spool_owner.handover_owner(spool, "public")
    # Assert
    assert owner is None


def test_workers_of_another_uid_without_an_owner_are_refused(spool, no_owner):
    # Arrange
    beat(spool)
    # Act
    # Assert
    with pytest.raises(_spool_owner.SpoolOwnershipError, match=ENV):
        _spool_owner.handover_owner(spool, "public", euid=ME[0] + 1)


@NOT_ROOT
def test_a_non_root_process_asked_to_chown_is_refused(spool, foreign_owner):
    # Arrange
    beat(spool)
    # Act
    # Assert
    with pytest.raises(_spool_owner.SpoolOwnershipError, match="only root"):
        _spool_owner.handover_owner(spool, "public")


def test_the_staged_job_is_handed_to_the_owner_before_enqueue(spool):
    # Arrange
    record = {"id": "a" * 24, "created_at": _pool.iso(_pool.utcnow())}
    # Act
    queued = _pool.submit(spool, "public", record, [("main.tex", b"x")], ME)
    # Assert
    assert {p.stat().st_uid for p in (queued, *queued.rglob("*"))} == {ME[0]}


@NOT_ROOT
def test_a_misconfigured_spool_is_a_non_retryable_503(spool, foreign_owner):
    # Arrange
    beat(spool)
    # Act
    response = _post(bundle())
    # Assert
    assert (
        response.status_code,
        response.json()["code"],
        response.json().get("retryable"),
    ) == (503, "writer.compile_misconfigured", False)


@NOT_ROOT
def test_a_refused_job_is_never_queued(spool, foreign_owner):
    # Arrange
    beat(spool)
    # Act
    _post(bundle())
    # Assert
    assert list((spool / "public" / "queued").iterdir()) == []


# EOF
