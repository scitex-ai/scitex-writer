#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_django/handlers/test_claim_link_source.py

"""The editor's "Link to source": list a project's data files, register a claim.

* ``GET api/claim-sources`` lists data files at the project root, including a
  hub project whose writer workspace is ``<project>/.scitex/writer``.
* ``POST api/claims`` refuses a source outside the project.
* In a hub, the claim endpoints run against the PROJECT's store: with no store
  for the project the claim is refused with a readable message and nothing is
  written to the server process's own store.

Real files, real Django request handling, real PostgreSQL where a store is
involved; no mocks.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

pytest.importorskip("django")
from django.test import Client, RequestFactory, override_settings  # noqa: E402
from django.urls import include, path  # noqa: E402
from scitex_sdk.ui import project_scope  # noqa: E402

from scitex_writer._django import services, views  # noqa: E402
from scitex_writer._django.handlers.claim_source import list_sources  # noqa: E402


def _workspace(root):
    (root / "00_shared").mkdir(parents=True)
    contents = root / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "results.tex").write_text("Accuracy reached 0.91.\n")
    return root


def _call(method: str, endpoint: str, workspace, body=None):
    factory = RequestFactory()
    url = f"/{endpoint}?working_dir={workspace}"
    if method == "POST":
        request = factory.post(
            url, data=json.dumps(body), content_type="application/json"
        )
    else:
        request = factory.get(url)
    request._dont_enforce_csrf_checks = True
    return views.api_dispatch(request, endpoint)


class TestClaimSources:
    def test_lists_data_files_of_a_standalone_project(self, tmp_path):
        # Arrange
        workspace = _workspace(tmp_path / "paper")
        (workspace / "results").mkdir()
        (workspace / "results" / "acc.json").write_text("{}")
        # Act
        files = list_sources(workspace)
        # Assert
        assert files == ["results/acc.json"]

    def test_hub_layout_lists_files_at_the_project_root(self, tmp_path):
        # Arrange: data at the project root, workspace under .scitex/writer.
        root = tmp_path / "study"
        workspace = _workspace(root / ".scitex" / "writer")
        (root / "data").mkdir()
        (root / "data" / "summary.csv").write_text("acc\n0.91\n")
        # Act
        files = list_sources(workspace)
        # Assert
        assert files == ["data/summary.csv"]

    def test_hidden_and_private_directories_are_skipped(self, tmp_path):
        # Arrange
        workspace = _workspace(tmp_path / "paper")
        for hidden in (".git", "GITIGNORED", "node_modules"):
            (workspace / hidden).mkdir()
            (workspace / hidden / "x.json").write_text("{}")
        # Act
        files = list_sources(workspace)
        # Assert
        assert files == []

    def test_endpoint_returns_the_list(self, tmp_path):
        # Arrange
        workspace = _workspace(tmp_path / "paper")
        (workspace / "out.json").write_text("{}")
        # Act
        response = _call("GET", "api/claim-sources", workspace)
        # Assert
        assert json.loads(response.content) == {"success": True, "files": ["out.json"]}


class TestSourceConfinement:
    @pytest.mark.parametrize("source", ["/etc/hostname", "../../outside.json"])
    def test_source_outside_the_project_is_refused(self, tmp_path, source):
        # Arrange
        workspace = _workspace(tmp_path / "paper")
        body = {
            "claim_id": "acc",
            "claim_type": "value",
            "value": {"value": 0.91},
            "output_file": source,
        }
        # Act
        response = _call("POST", "api/claims", workspace, body)
        # Assert
        assert response.status_code == 400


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


@pytest.fixture
def hub_without_store(tmp_path, clew_store):
    """The mounted editor in hub mode, no project store; the ENV store is up."""
    root = tmp_path / "owned"
    workspace = _workspace(root / ".scitex" / "writer")
    (root / "results").mkdir()
    (root / "results" / "acc.json").write_text('{"acc": 0.91}')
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


def _link(client) -> dict:
    response = client.post(
        "/plugin/writer/api/claims?project=owned",
        data=json.dumps(
            {
                "claim_id": "acc",
                "claim_type": "value",
                "value": {"value": 0.91},
                "output_file": "results/acc.json",
                "tex_file": "01_manuscript/contents/results.tex",
                "line_number": 1,
            }
        ),
        content_type="application/json",
    )
    return response.json()


class TestHubStoreBinding:
    def test_no_project_store_refuses_with_a_readable_message(self, hub_without_store):
        # Arrange
        client, _ = hub_without_store
        # Act
        result = _link(client)
        # Assert
        assert (
            result["success"],
            "No claim store is configured" in result["error"],
        ) == (
            False,
            True,
        )

    def test_nothing_is_written_to_the_server_store(self, hub_without_store):
        # Arrange
        import scitex_clew

        client, workspace = hub_without_store
        # Act
        _link(client)
        # Assert
        assert (
            scitex_clew.list_claims(
                file_path_prefix=str(workspace.resolve()), project_root=str(workspace)
            )
            == []
        )


def test_standalone_link_registers_the_claim(tmp_path, clew_store):
    # Arrange
    workspace = _workspace(tmp_path / "paper")
    (workspace / "results").mkdir()
    (workspace / "results" / "acc.json").write_text('{"acc": 0.91}')
    body = {
        "claim_id": "acc",
        "claim_type": "value",
        "value": {"value": 0.91},
        "output_file": "results/acc.json",
        "tex_file": "01_manuscript/contents/results.tex",
        "line_number": 1,
    }
    # Act
    result = json.loads(_call("POST", "api/claims", workspace, body).content)
    # Assert
    assert (result["success"], result.get("latex_usage")) == (True, "\\vclaim{acc}")


# EOF
