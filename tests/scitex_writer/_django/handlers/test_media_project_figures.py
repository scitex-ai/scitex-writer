"""Fig panel project figures: list FigRecipe output, insert it, thumbnail it."""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlsplit

import pytest
from django.http import Http404
from django.test import RequestFactory
from PIL import Image
from scitex_sdk.host import ProjectAccess

from scitex_writer._django.handlers import HANDLERS
from scitex_writer._django.handlers.media import (
    handle_add_project_figure,
    handle_figures,
    handle_project_figures,
    handle_thumbnail,
)
from scitex_writer._django.services import ProjectState


@pytest.fixture
def hub_project(tmp_path):
    """Hub layout: authorized project root, workspace at .scitex/writer."""
    root = tmp_path / "first-study"
    ws = root / ".scitex/writer"
    media = ws / "01_manuscript/contents/figures/caption_and_media"
    media.mkdir(parents=True)
    (ws / "00_shared").mkdir()
    (media / "01_example_figure.tex").write_text("\\label{fig:01_example_figure}")
    Image.new("RGB", (8, 8), "navy").save(root / "new_figure_001.png")
    (root / "new_figure_001.yaml").write_text("figrecipe: 1\n")
    access = ProjectAccess(id="owner/first-study", name="first-study", root=root)
    return access, ProjectState(project_dir=ws)


def _get(url, access):
    request = RequestFactory().get(url)
    request.writer_project_access = access
    return request


def _post(url, body, access):
    request = RequestFactory().post(
        url, data=json.dumps(body), content_type="application/json"
    )
    request.writer_project_access = access
    return request


def test_project_figure_endpoints_are_routed():
    # Arrange
    endpoints = ("api/project-figures", "api/project-figures/add")
    # Act
    methods = [HANDLERS[endpoint][1] for endpoint in endpoints]
    # Assert
    assert methods == [("GET",), ("POST",)]


def test_lists_figrecipe_output_from_the_authorized_project_root(hub_project):
    # Arrange
    access, project = hub_project
    # Act
    response = handle_project_figures(
        _get("/apps/writer/api/project-figures", access), project
    )
    rows = json.loads(response.content)["figures"]
    # Assert
    assert [(r["path"], r["recipe"], r["label"]) for r in rows] == [
        ("new_figure_001.png", "new_figure_001.yaml", None)
    ]


def test_project_thumbnail_url_is_an_app_relative_endpoint_with_scope(hub_project):
    # Arrange
    access, project = hub_project
    # Act
    response = handle_project_figures(
        _get("/apps/writer/api/project-figures", access), project
    )
    url = urlsplit(json.loads(response.content)["figures"][0]["thumbnail_url"])
    # Assert
    assert (url.path, parse_qs(url.query)) == (
        "api/thumbnail",
        {
            "kind": ["figures"],
            "scope": ["project"],
            "path": ["new_figure_001.png"],
        },
    )


def test_project_thumbnail_serves_a_real_png(hub_project):
    # Arrange
    access, project = hub_project
    listed = handle_project_figures(
        _get("/apps/writer/api/project-figures", access), project
    )
    endpoint = json.loads(listed.content)["figures"][0]["thumbnail_url"]
    # Act
    response = handle_thumbnail(_get("/apps/writer/" + endpoint, access), project)
    try:
        payload = b"".join(response.streaming_content)
    finally:
        response.close()
    # Assert
    assert payload.startswith(b"\x89PNG\r\n\x1a\n")


def test_add_returns_the_reference_to_insert(hub_project):
    # Arrange
    access, project = hub_project
    # Act
    response = handle_add_project_figure(
        _post(
            "/apps/writer/api/project-figures/add",
            {"path": "new_figure_001.png"},
            access,
        ),
        project,
    )
    # Assert
    assert (
        json.loads(response.content)["insert"] == "Figure~\\ref{fig:02_new_figure_001}"
    )


def test_added_figure_appears_in_the_manuscript_figure_list(hub_project):
    # Arrange
    access, project = hub_project
    handle_add_project_figure(
        _post(
            "/apps/writer/api/project-figures/add",
            {"path": "new_figure_001.png"},
            access,
        ),
        project,
    )
    # Act
    response = handle_figures(_get("/apps/writer/api/figures", access), project)
    figures = {
        f["name"]: f["media_path"] for f in json.loads(response.content)["figures"]
    }
    # Assert
    assert figures["02_new_figure_001"] == (
        "01_manuscript/contents/figures/caption_and_media/02_new_figure_001.png"
    )


@pytest.mark.parametrize("path", ["../escape.png", ".scitex/writer/x.png", "", None])
def test_add_refuses_paths_outside_project_figures(hub_project, path):
    # Arrange
    access, project = hub_project
    # Act
    response = handle_add_project_figure(
        _post("/apps/writer/api/project-figures/add", {"path": path}, access), project
    )
    # Assert
    assert response.status_code == 400


def test_inserted_figure_thumbnail_follows_its_link_inside_the_project(hub_project):
    # Arrange
    access, project = hub_project
    handle_add_project_figure(
        _post("/apps/writer/api/project-figures/add", {"path": "new_figure_001.png"}, access),
        project,
    )
    listed = handle_figures(_get("/apps/writer/api/figures", access), project)
    entry = {f["name"]: f for f in json.loads(listed.content)["figures"]}["02_new_figure_001"]
    # Act
    response = handle_thumbnail(
        _get("/apps/writer/" + entry["thumbnail_url"], access), project
    )
    try:
        payload = b"".join(response.streaming_content)
    finally:
        response.close()
    # Assert
    assert payload.startswith(b"\x89PNG\r\n\x1a\n")


@pytest.mark.parametrize("path", ["../../new_figure_001.png", "/etc/hosts"])
def test_workspace_thumbnail_names_cannot_climb_out_of_the_workspace(hub_project, path):
    # Arrange
    access, project = hub_project
    request = _get(f"/apps/writer/api/thumbnail?kind=figures&path={path}", access)
    # Act
    call = lambda: handle_thumbnail(request, project)  # noqa: E731
    # Assert
    with pytest.raises(Http404):
        call()
