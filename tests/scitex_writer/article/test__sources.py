#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/article/test__sources.py

"""Finding an application's bundles, and what happens when it misbehaves."""

from __future__ import annotations

import copy
from importlib.metadata import EntryPoint

import pytest

from scitex_writer.article import _sources
from scitex_writer.article._save import SAVE_SCHEMA_ID, removed_claims


class App:
    """A small application with one bundle, owned by ``ann``."""

    def __init__(self, bundle):
        self.bundle, self.version, self.calls = bundle, "v1", []
        self.can_edit, self.pdf_url, self.answer = True, None, None

    def open(self, project, user, bundle_id):
        if (project, user, bundle_id) != ("p1", "ann", "b1"):
            return None
        return _sources.OpenBundle(
            copy.deepcopy(self.bundle), self.version, self.can_edit, self.pdf_url
        )

    def save(self, project, user, request):
        self.calls.append((project, user, request))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer or {
            "schema": SAVE_SCHEMA_ID,
            "kind": "saved",
            "version": "v2",
            "removed_claims": removed_claims(self.bundle, request["changes"]),
        }


@pytest.fixture
def app(bundle):
    """The sample, with one more number that stands in section 0's text only."""
    bundle["claims"].append({**bundle["claims"][0], "id": "X99"})
    bundle["sections"][0]["body"] += "\n\n{{claim:X99}}"
    return App(bundle)


@pytest.fixture
def request_():
    return {
        "schema": SAVE_SCHEMA_ID,
        "kind": "request",
        "bundle_id": "b1",
        "base_version": "v1",
        "changes": [{"item": "sections/0", "text": "New text."}],
    }


def _raised(call, *args):
    """The error ``call`` raised, or ``None``."""
    try:
        call(*args)
    except (_sources.SourceError, _sources.SaveRequestError) as error:
        return error
    return None


def _entry(name, value="json:dumps"):
    return EntryPoint(name, value, _sources.GROUP)


def test_a_registered_application_is_found():
    # Arrange
    import json

    entries = [_entry("other", "json:loads"), _entry("app")]
    # Act
    found = _sources.find_source("app", entries)
    # Assert
    assert found is json.dumps


def test_an_unknown_name_finds_nothing():
    # Arrange
    entries = [_entry("app")]
    # Act
    found = _sources.find_source("nobody", entries)
    # Assert
    assert found is None


@pytest.mark.parametrize(
    "entries, code",
    [
        ([_entry("app"), _entry("app", "json:loads")], "ambiguous"),
        ([_entry("app", "no_such_module_xyz:SOURCE")], "failed"),
    ],
)
def test_an_application_that_cannot_be_used_is_an_error(entries, code):
    # Arrange
    name = "app"
    # Act
    error = _raised(_sources.find_source, name, entries)
    # Assert
    assert error.code == code


@pytest.mark.parametrize(
    "who", [("p1", "bob", "b1"), ("p1", "ann", "missing"), ("p2", "ann", "b1")]
)
def test_not_there_and_not_yours_look_the_same(app, who):
    # Arrange
    given = app
    # Act
    opened = _sources.open_bundle(given, *who)
    # Assert
    assert opened is None


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "//evil.example/x.pdf",
        "https://x/y",
        "/\\evil",
        "/\t/evil.example",
        "/\n/evil.example",
        "/x y",
        "/x.pdf\n",
        "",
    ],
)
def test_a_pdf_address_outside_this_site_is_refused(app, url):
    # Arrange
    app.pdf_url = url
    # Act
    error = _raised(_sources.open_bundle, app, "p1", "ann", "b1")
    # Assert
    assert error.code == "failed"


def test_a_bundle_that_is_not_valid_is_not_opened(app):
    # Arrange
    del app.bundle["title"]
    # Act
    error = _raised(_sources.open_bundle, app, "p1", "ann", "b1")
    # Assert
    assert error.code == "failed"


@pytest.fixture
def gone(app, request_):
    """The numbers the request takes away; the tests below agree to that."""
    return removed_claims(app.bundle, request_["changes"])


def test_numbers_that_would_go_are_asked_about_before_anything_is_sent(
    app, request_, gone
):
    # Arrange
    agreed = gone[:-1]
    # Act
    answer = _sources.save_bundle(app, "p1", "ann", request_, agreed)
    # Assert
    assert (bool(gone), answer, app.calls) == (True, _sources.Confirm(gone), [])


def test_a_save_reaches_the_application_with_the_hosts_project_and_user(
    app, request_, gone
):
    # Arrange
    given = request_
    # Act
    saved = _sources.save_bundle(app, "p1", "ann", given, gone)
    # Assert
    assert (saved.answer["version"], app.calls) == ("v2", [("p1", "ann", given)])


def test_a_user_without_the_bundle_never_reaches_save(app, request_):
    # Arrange
    user = "bob"
    # Act
    saved = _sources.save_bundle(app, "p1", user, request_)
    # Assert
    assert (saved, app.calls) == (None, [])


@pytest.mark.parametrize("read_only", [{"can_edit": False}, {"save": None}])
def test_what_is_read_only_is_not_sent_to_the_application(app, request_, read_only):
    # Arrange
    vars(app).update(read_only)
    # Act
    saved = _sources.save_bundle(app, "p1", "ann", request_)
    # Assert
    assert (saved.answer["kind"], app.calls) == ("forbidden", [])


def test_a_malformed_request_never_reaches_the_application(app, request_):
    # Arrange
    request_["changes"][0]["item"] = "sections/99"
    # Act
    error = _raised(_sources.save_bundle, app, "p1", "ann", request_)
    # Assert
    assert (type(error), app.calls) == (_sources.SaveRequestError, [])


@pytest.mark.parametrize("answer", [RuntimeError("secret path /srv/x"), {"kind": "ok"}])
def test_an_unclear_answer_says_so_and_keeps_details_out(app, request_, gone, answer):
    # Arrange
    app.answer = answer
    # Act
    error = _raised(_sources.save_bundle, app, "p1", "ann", request_, gone)
    # Assert
    assert (error.code, "secret" in str(error)) == ("unknown", False)


def test_a_different_list_of_removed_numbers_is_still_a_save(app, request_, gone):
    # Arrange
    app.answer = {
        "schema": SAVE_SCHEMA_ID,
        "kind": "saved",
        "version": "v2",
        "removed_claims": ["Z01"],
    }
    # Act
    saved = _sources.save_bundle(app, "p1", "ann", request_, gone)
    # Assert
    assert (saved.answer["kind"], saved.removed_differ) == ("saved", True)


def test_an_old_base_is_a_conflict_before_the_application_is_asked(app, request_):
    # Arrange
    app.version = "v5"
    # Act
    saved = _sources.save_bundle(app, "p1", "ann", request_)
    # Assert
    assert (saved.answer["kind"], saved.answer["current_version"], app.calls) == (
        "conflict",
        "v5",
        [],
    )


def test_a_save_that_overtakes_this_one_is_the_applications_to_tell(
    app, request_, gone
):
    # Arrange
    app.answer = {
        "schema": SAVE_SCHEMA_ID,
        "kind": "conflict",
        "current_version": "v2",
        "reason": "Someone saved v2 meanwhile.",
    }
    # Act
    saved = _sources.save_bundle(app, "p1", "ann", request_, gone)
    # Assert
    assert (saved.answer["kind"], saved.by_writer) == ("conflict", False)


# EOF
