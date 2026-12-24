#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_rest/_handlers.py

"""Handlers of the writer API: validate, spool, and read back compile jobs.

No TeX runs in this process. ``create_compile`` writes the validated bundle
into the spool shared with the sandboxed worker pool (:mod:`._pool`) and
answers 202 with the Job; the worker does the rest. Jobs are bound to the
caller that created them: a different caller gets the same 404 as an absent
job (API-E004).
"""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
from pathlib import Path

from scitex_logging import getLogger
from scitex_sdk.app.api_exec import ApiJob, ApiProblem

from .._compile._turned_off import TURNED_OFF_SENTENCE, compiling_is_off
from . import _pool, _spool_owner
from ._bundle import validate_bundle

logger = getLogger(__name__)

SPOOL_SETTING = "SCITEX_WRITER_COMPILE_SPOOL"
MAX_QUEUED = 20
#: Wall-clock limits per pool; the public profile may lower the public one.
WALL_SECONDS = {"public": 120.0, "member": 300.0}
MEMBER_MAX_PAGES = 500
MEMBER_MAX_PDF_BYTES = 100_000_000
RETRY_UNAVAILABLE = "60"
RETRY_QUEUE_FULL = "30"


def _not_found() -> ApiProblem:
    return ApiProblem(404, "api.not_found", "not found")


def spool() -> Path:
    """The spool directory (Django setting, else environment), or a 503."""
    value = None
    try:
        from django.conf import settings

        if settings.configured:
            value = getattr(settings, SPOOL_SETTING, None)
    except ImportError:  # pragma: no cover - django is a dependency
        value = None
    value = value or os.environ.get(SPOOL_SETTING)
    if not value:
        raise ApiProblem(
            503,
            "writer.compile_unavailable",
            "PDF compilation is not configured on this host",
            retryable=True,
            headers={"Retry-After": RETRY_UNAVAILABLE},
        )
    return Path(value)


def finished_jobs(job_id: str = "") -> list[dict]:
    """See :func:`scitex_writer.compile.finished_jobs`, the public name."""
    try:
        folder = spool()
    except ApiProblem:  # no compile service in this process
        return []
    keys = ("id", "owner", "created_at", "error")
    return [
        {key: record.get(key) for key in keys}
        for record in _pool.finished_records(folder, job_id)
    ]


def owner_of(call) -> str:
    """A hash of the caller identity; the identity itself is never stored."""
    return hashlib.sha256(call.caller.identity.encode()).hexdigest()


def pool_of(call) -> str:
    return "public" if call.priority_class == "public" else "member"


def job_view(record: dict, spool_dir: Path) -> dict:
    """The API-J001 Job of a spool record."""
    created = _pool.parse_iso(record["created_at"])
    started = record.get("started_at")
    waited_until = _pool.parse_iso(started) if started else _pool.utcnow()
    job = {
        "id": record["id"],
        "state": record["state"],
        "percent": record.get("percent", 0),
        "message": record.get("message", ""),
        "result": record.get("result"),
        "error": record.get("error"),
        "created_at": record["created_at"],
        "updated_at": record["updated_at"],
        "priority_class": record["priority_class"],
        "queued_seconds": max(0, int((waited_until - created).total_seconds())),
        "links": {"self": f"/api/v1/writer/jobs/{record['id']}"},
    }
    if record["state"] == "queued":
        ids = [r["id"] for r in _pool.queued_records(spool_dir, record["pool"])]
        job["queue_position"] = (
            ids.index(record["id"]) + 1 if record["id"] in ids else 1
        )
    return job


def _job_caps(call, pool: str) -> dict:
    limits = call.limits
    if limits is None:
        return {
            "wall_seconds": WALL_SECONDS[pool],
            "max_pages": MEMBER_MAX_PAGES,
            "max_pdf_bytes": MEMBER_MAX_PDF_BYTES,
        }
    return {
        "wall_seconds": float(limits.wall_seconds or WALL_SECONDS["public"]),
        "max_pages": int(limits.get("max_pages") or 50),
        "max_pdf_bytes": int(limits.get("max_pdf_bytes") or 20_000_000),
    }


def create_compile(call):
    """``writer.compiles.create``: validate, enqueue, answer the queued Job."""
    files = validate_bundle(call.params["files"], call.params["main"], call.limits)
    return enqueue(call, files, call.params["main"])


def enqueue(call, files: list, main: str, program: str = "pdflatex"):
    """Spool validated ``files`` as a compile job of ``main``; the queued Job."""
    if compiling_is_off():
        raise ApiProblem(
            503,
            "writer.compile_unavailable",
            TURNED_OFF_SENTENCE,
            retryable=True,
            headers={"Retry-After": RETRY_UNAVAILABLE},
        )
    spool_dir = spool()
    pool = pool_of(call)
    if not _pool.fresh_worker(spool_dir, pool):
        raise ApiProblem(
            503,
            "writer.compile_unavailable",
            f"no compile worker is running for the {pool} pool",
            retryable=True,
            headers={"Retry-After": RETRY_UNAVAILABLE},
        )
    if len(_pool.queued_records(spool_dir, pool)) >= MAX_QUEUED:
        raise ApiProblem(
            503,
            "writer.queue_full",
            f"the {pool} compile queue is full ({MAX_QUEUED} jobs)",
            retryable=True,
            headers={"Retry-After": RETRY_QUEUE_FULL},
        )
    try:
        owner = _spool_owner.handover_owner(spool_dir, pool)
    except _spool_owner.SpoolOwnershipError as exc:
        # A deployment fault, not the caller's: say so loudly, never queue a
        # job no worker can claim.
        logger.error("writer compile spool misconfigured: %s", exc)
        raise ApiProblem(
            503,
            "writer.compile_misconfigured",
            "the compile service is misconfigured; the operator has been told",
            retryable=False,
        ) from exc
    now = _pool.iso(_pool.utcnow())
    record = {
        "id": secrets.token_urlsafe(24),
        "owner": owner_of(call),
        "pool": pool,
        "priority_class": call.priority_class,
        "state": "queued",
        "percent": 0,
        "message": "waiting for a compile slot",
        "main": main,
        "program": program,
        "created_at": now,
        "updated_at": now,
        "result": None,
        "error": None,
        **_job_caps(call, pool),
    }
    _pool.submit(spool_dir, pool, record, files, owner)
    return ApiJob(job_view(record, spool_dir))


def _owned(call) -> tuple:
    spool_dir = spool()
    found = _pool.find_job(spool_dir, call.id or "")
    if found is None or found[1].get("owner") != owner_of(call):
        raise _not_found()
    return spool_dir, found[0], found[1]


def get_job(call):
    """``writer.jobs.get``: the caller's own compile job."""
    spool_dir, _job_dir, record = _owned(call)
    return job_view(record, spool_dir)


def get_compile(call):
    """``writer.compiles.get``: the PDF (on success) and the log tail."""
    _spool_dir, job_dir, record = _owned(call)
    if record["state"] not in ("succeeded", "failed"):
        raise ApiProblem(
            409,
            "writer.compile_pending",
            f"the compile is {record['state']}; poll the job",
            retryable=True,
        )
    out = {
        "id": record["id"],
        "state": record["state"],
        "pages": (record.get("result") or {}).get("pages"),
        "pdf_bytes": (record.get("result") or {}).get("pdf_bytes"),
        "log_tail": _read_text(job_dir / "log.txt"),
        "expires_at": record.get("expires_at"),
        "error": record.get("error"),
    }
    pdf = job_dir / "output.pdf"
    if record["state"] == "succeeded" and pdf.is_file():
        out["pdf_base64"] = base64.b64encode(pdf.read_bytes()).decode("ascii")
    return out


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


__all__ = ["create_compile", "get_compile", "get_job", "job_view", "spool"]

# EOF
