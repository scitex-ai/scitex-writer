"""A Writer page that cannot open its project answers a page, never raw JSON.

Seen on a hub (2026-12-06): Writer opened on a project that was still being
created showed ``{"error": "Writer workspace is not available"}`` as the whole
page. Page navigations now get a short HTML page with the same status; API
requests keep their JSON refusals.

Real leaf mount, SDK providers and temp directories; no Hub, no network.
"""

import json

import pytest
from django.test import Client, override_settings
from django.utils import translation

from scitex_writer._django import services

from . import test__host_boundary as boundary
from .test__host_boundary import Storage, projects, workspace

MODULE = boundary.__name__


@pytest.fixture
def client_for(tmp_path):
    def make(root):
        services._project_cache.clear()
        projects.selected = "owned"
        return override_settings(
            SCITEX_APP_MODE="hub",
            ROOT_URLCONF=MODULE,
            ALLOWED_HOSTS=["testserver"],
            MIDDLEWARE=[MODULE + ".SessionIdentity"],
            LOGIN_URL="/login/",
            SCITEX_PROJECT_PROVIDER=MODULE + ".projects",
            SCITEX_PROJECT_STORAGE=Storage(root),
        )

    yield make
    services._project_cache.clear()


def _get(path, **headers):
    return Client().get(path, HTTP_AUDIT_SESSION="synthetic", **headers)


@pytest.mark.parametrize("route", ["", "viewer/"])
def test_page_on_a_project_without_workspace_is_an_html_page(
    tmp_path, client_for, route
):
    # Arrange: the project root exists, its Writer workspace does not (yet).
    root = tmp_path / "owned"
    root.mkdir()
    with client_for(root):
        # Act
        response = _get("/plugin/writer/" + route + "?project=owned")
    body = response.content.decode()
    # Assert
    assert (
        response.status_code,
        response["Content-Type"].split(";")[0],
        body.lstrip().lower().startswith("<!doctype html>"),
        "This project has no Writer manuscript yet" in body,
        '{"error"' in body,
    ) == (404, "text/html", True, True, False)


def test_api_on_a_project_without_workspace_keeps_its_json_refusal(
    tmp_path, client_for
):
    # Arrange
    root = tmp_path / "owned"
    root.mkdir()
    with client_for(root):
        # Act
        response = _get("/plugin/writer/ping?project=owned")
    # Assert
    assert (response.status_code, json.loads(response.content)) == (
        404,
        {"error": "This project has no Writer manuscript yet"},
    )


@pytest.mark.parametrize(
    "accept, expected",
    [
        ("application/json", ("application/json", True)),
        ("text/html,application/xhtml+xml,*/*;q=0.8", ("text/html", False)),
    ],
)
def test_page_route_answers_json_to_a_client_that_asks_only_for_json(
    tmp_path, client_for, accept, expected
):
    # Arrange: a host API client calls the page route with Accept: application/json.
    root = tmp_path / "owned"
    root.mkdir()
    with client_for(root):
        # Act
        response = _get("/plugin/writer/?project=owned", HTTP_ACCEPT=accept)
    # Assert
    assert (
        response["Content-Type"].split(";")[0],
        response.content.startswith(b'{"error"'),
    ) == expected


def test_missing_host_capability_on_a_page_is_an_html_page(tmp_path, client_for):
    # Arrange
    root = tmp_path / "owned"
    workspace(root / ".scitex/writer")
    with client_for(root), override_settings(SCITEX_PROJECT_STORAGE=""):
        # Act
        response = _get("/plugin/writer/")
    # Assert
    assert (response.status_code, response["Content-Type"].split(";")[0]) == (
        503,
        "text/html",
    )


def test_page_on_a_ready_project_still_opens_the_editor(tmp_path, client_for):
    # Arrange
    root = tmp_path / "owned"
    workspace(root / ".scitex/writer")
    with client_for(root):
        # Act
        response = _get("/plugin/writer/?project=owned")
    # Assert
    assert (
        response.status_code,
        "data-writer-unavailable" in response.content.decode(),
    ) == (
        200,
        False,
    )


@pytest.mark.parametrize(
    "language, said",
    [("en", "ask the person who invited you"), ("ja", "招待した人に聞いてください")],
)
def test_who_was_invited_reads_what_to_do_in_their_language(
    tmp_path, client_for, language, said
):
    # Arrange
    root = tmp_path / "owned"
    root.mkdir()
    with client_for(root), translation.override(language):
        # Act
        response = _get("/plugin/writer/?project=owned")
    words = " ".join(response.content.decode().split())
    # Assert
    assert (f'<html lang="{language}">' in words, said in words) == (True, True)
