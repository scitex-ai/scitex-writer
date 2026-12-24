#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: src/scitex_writer/_rest/_handlers.py

"""The compile API through the real SDK serving path (Django test client)."""

from __future__ import annotations

import json

import pytest
from django.test import Client, override_settings

from scitex_writer._rest import _pool
from scitex_writer.compile import finished_jobs

from ._support import beat, bundle

COMPILES = "/api/v1/writer/compiles"


def _post(body, token=None, key="k1"):
    headers = {}
    if token:
        headers["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    if key:
        headers["HTTP_IDEMPOTENCY_KEY"] = key
    return Client().post(
        COMPILES, json.dumps(body), content_type="application/json", **headers
    )


def _get(path, token=None):
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
    return Client().get(path, **headers)


def test_no_worker_heartbeat_is_a_503_with_retry_after(spool):
    # Arrange
    # Act
    response = _post(bundle())
    # Assert
    assert (response.status_code, response.json()["code"], response["Retry-After"]) == (
        503,
        "writer.compile_unavailable",
        "60",
    )


def test_compiling_turned_off_is_a_503_and_queues_nothing(spool):
    # Arrange
    import os

    from scitex_writer._compile._turned_off import (
        COMPILE_OFF_ENV,
        TURNED_OFF_SENTENCE,
    )

    beat(spool)
    os.environ[COMPILE_OFF_ENV] = "1"
    try:
        # Act
        response = _post(bundle())
    finally:
        del os.environ[COMPILE_OFF_ENV]
    # Assert
    assert (
        response.status_code,
        response.json()["detail"],
        _pool.queued_records(spool, "public"),
    ) == (503, TURNED_OFF_SENTENCE, [])


def test_a_stale_heartbeat_counts_as_no_worker(spool):
    # Arrange
    import os
    import time

    old = time.time() - 120
    os.utime(beat(spool), (old, old))
    # Act
    response = _post(bundle())
    # Assert
    assert response.json()["code"] == "writer.compile_unavailable"


def test_no_spool_configured_is_a_503(spool):
    # Arrange
    with override_settings(SCITEX_WRITER_COMPILE_SPOOL=None):
        # Act
        response = _post(bundle())
    # Assert
    assert response.json()["code"] == "writer.compile_unavailable"


def test_an_anonymous_compile_is_queued_in_the_public_pool(spool):
    # Arrange
    beat(spool)
    # Act
    response = _post(bundle())
    # Assert
    job = response.json()["job"]
    assert (response.status_code, job["state"], job["priority_class"]) == (
        202,
        "queued",
        "public",
    )


def test_the_bundle_lands_in_the_queue_on_disk(spool):
    # Arrange
    beat(spool)
    # Act
    job = _post(bundle())
    # Assert
    job_id = job.json()["job"]["id"]
    assert (spool / "public" / "queued" / job_id / "src" / "main.tex").is_file()


def test_a_member_compile_goes_to_the_member_pool(spool):
    # Arrange
    beat(spool, "member")
    # Act
    response = _post(bundle(), token="member-key")
    # Assert
    assert _pool.find_job(spool, response.json()["job"]["id"])[1]["pool"] == "member"


def test_a_full_queue_is_a_503_queue_full(spool):
    # Arrange
    beat(spool)
    for i in range(20):
        _post(bundle(), key=f"fill-{i}")
    # Act
    response = _post(bundle(), key="one-more")
    # Assert
    assert (response.status_code, response.json()["code"]) == (503, "writer.queue_full")


def test_the_owner_can_poll_the_job(spool):
    # Arrange
    beat(spool, "member")
    job_id = _post(bundle(), token="member-key").json()["job"]["id"]
    # Act
    response = _get(f"/api/v1/writer/jobs/{job_id}", token="member-key")
    # Assert
    assert (response.status_code, response.json()["data"]["queue_position"]) == (200, 1)


def test_another_caller_gets_404_for_a_job(spool):
    # Arrange
    beat(spool, "member")
    job_id = _post(bundle(), token="member-key").json()["job"]["id"]
    # Act
    response = _get(f"/api/v1/writer/jobs/{job_id}", token="other-key")
    # Assert
    assert (response.status_code, response.json()["code"]) == (404, "api.not_found")


def test_an_absent_job_is_the_same_404(spool):
    # Arrange
    # Act
    response = _get("/api/v1/writer/jobs/" + "A" * 32, token="member-key")
    # Assert
    assert (response.status_code, response.json()["code"]) == (404, "api.not_found")


def test_a_pending_compile_is_a_409(spool):
    # Arrange
    beat(spool, "member")
    job_id = _post(bundle(), token="member-key").json()["job"]["id"]
    # Act
    response = _get(f"/api/v1/writer/compiles/{job_id}", token="member-key")
    # Assert
    assert response.json()["code"] == "writer.compile_pending"


def test_a_traversal_path_is_refused_over_the_api(spool):
    # Arrange
    beat(spool)
    body = bundle(("main.tex", b"x"), ("../../etc/x.tex", b"x"))
    # Act
    response = _post(body)
    # Assert
    assert (response.status_code, response.json()["code"]) == (
        400,
        "writer.invalid_bundle",
    )


def test_write18_is_refused_over_the_api(spool):
    # Arrange
    beat(spool)
    body = bundle(("main.tex", rb"\immediate\write18{id}"))
    # Act
    response = _post(body)
    # Assert
    assert (response.status_code, response.json()["code"]) == (
        422,
        "writer.forbidden_primitive",
    )


def test_the_public_profile_caps_the_bundle(spool):
    # Arrange
    beat(spool)
    profile = {
        "pdf-compile-public": {"extra": {"max_bundle_bytes": 10, "max_files": 200}}
    }
    with override_settings(SCITEX_API_LIMITS_PROFILES=profile):
        # Act
        response = _post(bundle())
    # Assert
    assert (response.status_code, response.json()["limit"]) == (413, "max_bundle_bytes")


def test_an_unknown_body_key_is_refused(spool):
    # Arrange
    beat(spool)
    # Act
    response = _post({**bundle(), "engine": "lualatex"})
    # Assert
    assert response.json()["code"] == "api.unknown_parameter"


def test_a_replayed_idempotency_key_returns_the_same_job(spool):
    # Arrange
    beat(spool)
    first = _post(bundle(), key="same").json()["job"]["id"]
    # Act
    again = _post(bundle(), key="same")
    # Assert
    assert (again.json()["job"]["id"], again["Idempotent-Replayed"]) == (first, "true")


# ``scitex_writer.compile.finished_jobs``: what a host reads of the compiles.

DONE = "done-job-0123456789abcdef"
FAILED = "failed-job-0123456789abcd"
RUNNING = "running-job-0123456789abc"
PROBLEM = {"code": "writer.compile_failed", "status": 422}


def _keep(spool, pool, stage, job_id, error=None):
    folder = _pool.pool_dir(spool, pool) / stage / job_id
    folder.mkdir()
    record = {
        "id": job_id,
        "owner": "0a1b",
        "created_at": "2026-12-24T10:00:00Z",
        "error": error,
        "state": "failed" if error else "succeeded",
        "main": "main.tex",
    }
    _pool.write_json(folder / "job.json", record)


@pytest.fixture
def jobs(spool):
    _keep(spool, "public", "done", DONE)
    _keep(spool, "member", "done", FAILED, PROBLEM)
    _keep(spool, "public", "running", RUNNING)
    return spool


def test_every_finished_job_is_listed_and_no_other(jobs):
    # Arrange
    finished = {DONE, FAILED}
    # Act
    listed = {job["id"] for job in finished_jobs()}
    # Assert
    assert listed == finished


def test_a_job_says_who_asked_when_and_what_went_wrong(jobs):
    # Arrange
    expected = {
        "id": FAILED,
        "owner": "0a1b",
        "created_at": "2026-12-24T10:00:00Z",
        "error": PROBLEM,
    }
    # Act
    listed = finished_jobs(FAILED)
    # Assert
    assert listed == [expected]


@pytest.mark.parametrize(
    "job_id",
    [RUNNING, "unknown-job-0123456789abc", "../done/" + DONE, "*", DONE + "\n"],
    ids=["running", "unknown", "a path", "a pattern", "a line end"],
)
def test_no_other_id_finds_anything(jobs, job_id):
    # Arrange
    asked = job_id
    # Act
    listed = finished_jobs(asked)
    # Assert
    assert listed == []


def test_without_a_compile_service_there_are_none(jobs):
    # Arrange
    with override_settings(SCITEX_WRITER_COMPILE_SPOOL=None):
        # Act
        listed = finished_jobs()
    # Assert
    assert listed == []

