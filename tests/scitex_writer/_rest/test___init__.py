#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: src/scitex_writer/_rest/__init__.py

"""The declaration: contract suite, entry point, and real-HTTP anonymous calls."""

from __future__ import annotations

import base64
import json
import threading
import time
import urllib.request
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, make_server

import pytest
import tomllib
from scitex_sdk.testing.api_contract import assert_contract

from scitex_writer._rest import PLUGIN

from ._support import NO_TEX, beat, bundle, start_worker, stop_worker, worker_command

_PYPROJECT = Path(__file__).resolve().parents[3] / "pyproject.toml"


def test_the_plugin_meets_the_api_contract():
    # Arrange
    # Act
    try:
        assert_contract(PLUGIN, target="scitex_writer._rest:PLUGIN")
        violations = ""
    except AssertionError as exc:
        violations = str(exc)
    # Assert
    assert violations == ""


def test_the_entry_point_publishes_the_plugin():
    # Arrange
    groups = tomllib.loads(_PYPROJECT.read_text())["project"]["entry-points"]
    # Act
    target = groups["scitex.apis"]["writer"]
    # Assert
    assert target == "scitex_writer._rest:PLUGIN"


def test_every_operation_is_public_eligible():
    # Arrange
    from scitex_sdk.app.api_ops import operations

    # Act
    exposures = {op.exposure for op in operations(PLUGIN)}
    # Assert
    assert exposures == {"public_eligible"}


# ------------------------------------------------------------------ real HTTP


class _Quiet(WSGIRequestHandler):
    def log_message(self, *args):
        pass


class _Server:
    def __enter__(self):
        from django.core.handlers.wsgi import WSGIHandler

        self.server = make_server("127.0.0.1", 0, WSGIHandler(), handler_class=_Quiet)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}/api/v1/writer"
        return self

    def __exit__(self, *exc):
        self.server.shutdown()

    def call(self, path, body=None, key=None):
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Idempotency-Key"] = key
        request = urllib.request.Request(
            self.base + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers=headers,
            method="POST" if body is not None else "GET",
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read())


def test_an_anonymous_compile_is_accepted_over_real_http(spool):
    # Arrange
    beat(spool)
    with _Server() as server:
        # Act
        status, body = server.call("/compiles", bundle(), key="http-1")
    # Assert
    assert (status, body["job"]["state"], body["job"]["priority_class"]) == (
        202,
        "queued",
        "public",
    )


@pytest.mark.skipif(worker_command("/nonexistent") is None, reason=NO_TEX)
def test_an_anonymous_compile_end_to_end_over_real_http(spool):
    # Arrange
    worker = start_worker(spool, "public")
    try:
        with _Server() as server:
            _, accepted = server.call("/compiles", bundle(), key="http-e2e")
            job_id = accepted["job"]["id"]
            deadline = time.monotonic() + 240
            state = "queued"
            while state in ("queued", "running") and time.monotonic() < deadline:
                time.sleep(0.5)
                state = server.call(f"/jobs/{job_id}")[1]["data"]["state"]
            # Act
            _, out = server.call(f"/compiles/{job_id}")
    finally:
        stop_worker(worker)
    # Assert
    pdf = base64.b64decode(out["data"]["pdf_base64"])
    assert (out["data"]["state"], out["data"]["pages"], pdf[:5]) == (
        "succeeded",
        1,
        b"%PDF-",
    )
