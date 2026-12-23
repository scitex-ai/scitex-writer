#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_django/test_article_page.py

"""An application's article on its own page: who may see it, and what a save does."""

from __future__ import annotations

import json
import sys
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from django.test import Client, override_settings
from django.urls import include, path

from scitex_writer import article
from scitex_writer.article import _sources
from scitex_writer.article._save import SAVE_SCHEMA_ID, removed_claims

SAMPLE = _sources.__file__.replace("_sources.py", "examples/sample-ja/article.json")
urlpatterns = [path("writer/", include("scitex_writer._django.urls"))]


class Identity:
    """Test-only sign-in: the header names the user."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        name = request.headers.get("Test-User")
        request.user = SimpleNamespace(is_authenticated=bool(name), username=name)
        return self.get_response(request)


class Projects:
    def list_projects(self, request):
        from scitex_sdk.ui.project_scope import ProjectEntry

        return [ProjectEntry("owned", "Owned")]

    def last_visited(self, request):
        return "owned"

    def remember(self, request, project_id):
        pass


projects = Projects()


class Storage:
    def __init__(self, root):
        self.root, self.writable = root, True

    def project_path(self, project_id, request):
        return self.root if project_id == "owned" else None

    def can_write(self, project_id, request):
        return self.writable


def sample() -> dict:
    """The sample, with one more number that stands in section 0's text only."""
    bundle = article.load_bundle(SAMPLE)
    bundle["claims"].append({**bundle["claims"][0], "id": "X99"})
    bundle["sections"][0]["body"] += "\n\n{{claim:X99}}"
    return bundle


class App:
    """The application: one bundle, open to ``ann`` only."""

    def __init__(self):
        self.bundle, self.saves = sample(), []
        self.answer = None

    def open(self, project, user, bundle_id):
        if (project.id, user.username, bundle_id) == ("owned", "ann", "b/1"):
            return article.OpenBundle(self.bundle, "v1", True, "/app/v1.pdf")
        return None

    def save(self, project, user, request):
        self.saves.append((project.id, user.username))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer or {
            "schema": SAVE_SCHEMA_ID,
            "kind": "saved",
            "version": "v2",
            "removed_claims": removed_claims(self.bundle, request["changes"]),
        }


APP = SimpleNamespace(now=None)


class Registered:
    """What the installed application registers: hands over to ``APP.now``."""

    def open(self, *asked):
        return APP.now.open(*asked)

    def save(self, *asked):
        return APP.now.save(*asked)


SOURCE = Registered()


@contextmanager
def installed(folder):
    """A real, tiny installed package that registers ``SOURCE`` as ``app``."""
    package = folder / "small_app-1.0.dist-info"
    package.mkdir()
    (package / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: small-app\nVersion: 1.0\n"
    )
    (package / "entry_points.txt").write_text(
        f"[{_sources.GROUP}]\napp = {__name__}:SOURCE\n"
    )
    sys.path.insert(0, str(folder))
    try:
        yield
    finally:
        sys.path.remove(str(folder))


@pytest.fixture
def site(tmp_path):
    APP.now, storage = App(), Storage(tmp_path)
    (tmp_path / "packages").mkdir()
    with (
        installed(tmp_path / "packages"),
        override_settings(
            SCITEX_APP_MODE="hub",
            ROOT_URLCONF=__name__,
            ALLOWED_HOSTS=["testserver"],
            MIDDLEWARE=[__name__ + ".Identity"],
            LOGIN_URL="/login/",
            SCITEX_PROJECT_PROVIDER=__name__ + ".projects",
            SCITEX_PROJECT_STORAGE=storage,
        ),
    ):
        yield SimpleNamespace(
            client=Client(enforce_csrf_checks=True), app=APP.now, storage=storage
        )


ASK = "?source=app&bundle=b/1"


def _get(site, what="data/", ask=ASK, user="ann"):
    return site.client.get(f"/writer/article/{what}{ask}", HTTP_TEST_USER=user)


def _post(site, body, user="ann", token=None, ask=ASK):
    if token is None:
        _get(site, "")
        token = site.client.cookies["csrftoken"].value
    return site.client.post(
        f"/writer/article/save/{ask}",
        data=body if isinstance(body, str) else json.dumps(body),
        content_type="application/json",
        HTTP_TEST_USER=user,
        HTTP_X_CSRFTOKEN=token,
    )


def _body(text="{{claim:F01}} {{claim:F02}}", confirmed=None, **request):
    sent = {
        "schema": SAVE_SCHEMA_ID,
        "kind": "request",
        "bundle_id": "b/1",
        "base_version": "v1",
        "changes": [{"item": "sections/0", "text": text}],
        **request,
    }
    return {"request": sent, "confirmed_removed": confirmed or []}


def test_the_page_holds_no_word_of_the_article(site):
    # Arrange
    title = site.app.bundle["title"]
    # Act
    response = _get(site, "")
    # Assert
    assert (response.status_code, title in response.content.decode()) == (200, False)


def test_the_article_is_given_as_data_with_its_numbers(site):
    # Arrange
    texts = [section["body"] for section in site.app.bundle["sections"]]
    # Act
    data = _get(site).json()
    # Assert
    assert (
        [entry["text"] for entry in data["texts"]][1:],
        data["can_edit"],
        "F01" in data["claims"],
        data["pdf_url"],
    ) == (texts, True, True, "/app/v1.pdf")


def test_an_article_with_nothing_but_the_required_fields_is_shown(site):
    # Arrange
    site.app.bundle = {
        "schema": "scitex-writer.article-bundle/v1",
        "title": "T",
        "issue": {"publication": "P", "number": "1", "date": "2027-01"},
        "sections": [{"heading": "H", "body": "B"}],
    }
    # Act
    response = _get(site)
    # Assert
    assert (response.status_code, response.json()["texts"]) == (
        200,
        [{"item": "sections/0", "heading": "H", "text": "B"}],
    )


@pytest.mark.parametrize("what", ["", "data/"])
@pytest.mark.parametrize(
    "ask, user",
    [
        ("?source=app&bundle=missing", "ann"),
        ("?source=app&bundle=b/1", "bob"),
        ("?source=nobody&bundle=b/1", "ann"),
        ("", "ann"),
    ],
)
def test_not_there_not_yours_and_no_such_application_answer_the_same(
    site, what, ask, user
):
    # Arrange
    expected = _get(site, what, "?source=app&bundle=other").content
    # Act
    response = _get(site, what, ask, user)
    # Assert
    assert (response.status_code, response.content) == (404, expected)


def test_a_project_one_may_only_read_is_read_only(site):
    # Arrange
    site.storage.writable = False
    # Act
    data = _get(site).json()
    # Assert
    assert data["can_edit"] is False


def test_a_save_is_made_for_the_signed_in_user(site):
    # Arrange
    body = _body(text=site.app.bundle["sections"][0]["body"] + " More.")
    # Act
    response = _post(site, body)
    # Assert
    assert (response.json()["version"], site.app.saves) == ("v2", [("owned", "ann")])


def test_numbers_that_go_are_asked_about_first(site):
    # Arrange
    body = _body(text="No number.")
    # Act
    answer = _post(site, body).json()
    # Assert
    assert (answer["kind"], bool(answer["removed"]), site.app.saves) == (
        "confirm",
        True,
        [],
    )


def test_numbers_that_go_are_saved_once_agreed(site):
    # Arrange
    gone = _post(site, _body(text="No number.")).json()["removed"]
    # Act
    answer = _post(site, _body(text="No number.", confirmed=gone)).json()
    # Assert
    assert (answer["kind"], answer["removed_claims"]) == ("saved", gone)


@pytest.mark.parametrize(
    "given, writable, status",
    [
        pytest.param({"token": "x" * 32}, True, 403, id="no token"),
        pytest.param({"user": ""}, True, 401, id="signed out"),
        pytest.param({}, False, 403, id="read only"),
        pytest.param({"user": "bob"}, True, 404, id="not mine"),
    ],
)
def test_a_save_that_is_not_allowed_never_reaches_the_application(
    site, given, writable, status
):
    # Arrange
    _get(site, "")
    site.storage.writable = writable
    own = {"token": site.client.cookies["csrftoken"].value}
    # Act
    response = _post(site, _body(), **{**own, **given})
    # Assert
    assert (response.status_code, site.app.saves) == (status, [])


@pytest.mark.parametrize(
    "body",
    [
        "not json",
        "[]",
        "{}",
        {"request": None},
        _body(bundle_id="another"),
        _body(user="bob"),
        {**_body(), "confirmed_removed": [1]},
        {**_body(), "confirmed_removed": None},
    ],
)
def test_a_malformed_save_is_refused_and_never_reaches_the_application(site, body):
    # Arrange
    given = body
    # Act
    response = _post(site, given)
    # Assert
    assert (response.status_code, response.json(), site.app.saves) == (
        400,
        {"error": "invalid"},
        [],
    )


def test_an_error_of_the_application_shows_no_detail(site):
    # Arrange
    site.app.answer = RuntimeError("password in /srv/secret")
    body = _body(text=site.app.bundle["sections"][0]["body"] + " More.")
    # Act
    response = _post(site, body)
    # Assert
    assert (response.status_code, response.json()) == (502, {"error": "unknown"})


def test_without_a_host_there_is_no_article(site):
    # Arrange
    with override_settings(SCITEX_APP_MODE="standalone"):
        # Act
        response = _get(site)
    # Assert
    assert response.status_code == 404


# EOF
