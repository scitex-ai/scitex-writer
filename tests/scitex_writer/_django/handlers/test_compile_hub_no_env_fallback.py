#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_django/handlers/test_compile_hub_no_env_fallback.py

"""A hub without a project store never falls back to the process's store.

Inside a hub, the server process's environment store (``SCITEX_STORE_DSN``)
belongs to the deployment, not to any tenant. If the editor compile fell back
to it when the host reports no project store, one tenant's claims would be
read from (and migrated into) the deployment's shared store. These tests drive
the real mounted editor (hub mode, real SDK host boundary, real Django client)
with the environment store REACHABLE and HOLDING the manuscript's claim, and
no ``SCITEX_PROJECT_STORE`` configured: the compile must go on WITHOUT claim
values (never refused for a missing store) and read nothing from that store.

Standalone mode keeps the environment path (``test__compile_claims_store``).
"""

from __future__ import annotations

import json
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("django")
from django.test import Client, override_settings  # noqa: E402
from django.urls import include, path  # noqa: E402
from scitex_sdk.ui import project_scope  # noqa: E402

from scitex_writer._django import services  # noqa: E402
from scitex_writer._mcp.handlers._claim import add_claim  # noqa: E402


class SessionIdentity:
    """Test-only identity injection; creates no user rows or accounts."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.user = SimpleNamespace(is_authenticated=True)
        return self.get_response(request)


class Projects:
    def list_projects(self, request):
        return [project_scope.ProjectEntry("owned", "Owned")]

    def last_visited(self, request):
        return "owned"

    def remember(self, request, project_id):
        return None


projects = Projects()


class Storage:
    def __init__(self, root):
        self.root = root

    def project_path(self, project_id, request):
        return self.root if project_id == "owned" else None

    def can_write(self, project_id, request):
        return True


urlpatterns = [path("plugin/writer/", include("scitex_writer._django.urls"))]


def _workspace(root):
    (root / "00_shared").mkdir(parents=True)
    contents = root / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "results.tex").write_text("Accuracy reached \\vclaim{acc}.\n")
    return root


@pytest.fixture
def hub_editor(tmp_path, clew_store):
    """The mounted editor in hub mode; the ENV store holds the claim."""
    root = tmp_path / "owned"
    workspace = _workspace(root / ".scitex" / "writer")
    # Registered through the environment path: the deployment's store now
    # holds this manuscript's claim, and claims.json lists it.
    assert add_claim(str(workspace), "acc", "value", {"value": 0.91})["success"]
    services._project_cache.clear()
    with override_settings(
        SCITEX_APP_MODE="hub",
        ROOT_URLCONF=__name__,
        ALLOWED_HOSTS=["testserver"],
        MIDDLEWARE=[__name__ + ".SessionIdentity"],
        SCITEX_PROJECT_PROVIDER=__name__ + ".projects",
        SCITEX_PROJECT_STORAGE=Storage(root),
        SCITEX_PROJECT_STORE=None,
    ):
        yield Client(), workspace
    services._project_cache.clear()


def _compile(client) -> dict:
    """POST the editor's compile and wait for its thread to finish."""
    started = client.post(
        "/plugin/writer/api/compile?project=owned",
        data=json.dumps({"doc_type": "manuscript"}),
        content_type="application/json",
    )
    assert started.status_code == 200, started.content
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        status = client.get("/plugin/writer/api/compile/status?project=owned").json()
        if not status["compiling"]:
            return status["result"]
        time.sleep(0.2)
    raise TimeoutError("editor compile did not finish")


def test_control_the_env_store_is_reachable_and_holds_the_claim(hub_editor):
    # Arrange: without this control a refusal could just mean "store down".
    from scitex_writer._mcp.handlers._claim import render_claims

    _, workspace = hub_editor
    # Act
    result = render_claims(str(workspace))
    # Assert
    assert (result["success"], result["claims_count"]) == (True, 1)


def test_hub_without_project_store_is_not_refused_for_claims(hub_editor):
    # Arrange
    client, _ = hub_editor
    # Act
    result = _compile(client)
    # Assert
    assert result.get("reason") != "claims-render-failed", result


def test_hub_without_project_store_renders_no_value_from_the_env_store(hub_editor):
    # Arrange
    client, workspace = hub_editor
    # Act
    _compile(client)
    # Assert: the file exists (the compile went on) and holds no env value.
    rendered = (workspace / "00_shared" / "claims_rendered.tex").read_text()
    assert "0.91" not in rendered


# EOF
