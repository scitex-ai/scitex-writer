#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for _django/handlers/annotation.py (the /api/annotations handler).

Real Django RequestFactory + a REAL store in a throwaway PostgreSQL schema
(``pg_schema``) — never a mock and never the live fleet store. ``pg_schema``
repoints ``SCITEX_CARDS_DB`` as well, which is what keeps the handler's emit
seam off the live cards board: the handler passes NO explicit cards store, so
before that isolation existed every POST here commented on the real
``writer-annotations-*`` card. The rail stays optional, so the notify tests
``pytest.importorskip("scitex_cards")``. No mocks (STX-NM002); one assert per
test (STX-TQ007).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from django.test import RequestFactory, override_settings

from scitex_writer._annotations import list_annotations
from scitex_writer._django import views
from scitex_writer._django.handlers.annotation import handle_add_annotation
from scitex_writer._django.services import ProjectState

from ..test__editing_now import User


@pytest.fixture
def project_dir(tmp_path):
    p = tmp_path / "myproj"
    (p / "01_manuscript" / "contents").mkdir(parents=True)
    (p / "01_manuscript" / "contents" / "01_intro.tex").write_text(r"\section{Intro}")
    (p / "00_shared" / "bib_files").mkdir(parents=True)
    (p / "00_shared" / "bib_files" / "bibliography.bib").write_text(
        "@article{foo2024, title={Foo}}\n"
    )
    return str(p)


@pytest.fixture
def seeded_card(seed_card) -> str:
    """The manuscript's owning card, on the throwaway board."""
    return seed_card("writer-annotations-myproj", "annotations for myproj")


def _post(project: str, body: dict):
    rf = RequestFactory()
    request = rf.post(
        f"/api/annotations?working_dir={project}",
        data=json.dumps(body),
        content_type="application/json",
    )
    request._dont_enforce_csrf_checks = True  # Handler unit test; boundary tests enforce CSRF.
    return views.api_dispatch(request, "api/annotations")


def _text_body(text: str = "please clarify") -> dict:
    return {"page": 2, "doc_type": "manuscript", "payload": {"text": text}}


def test_post_returns_200(pg_schema: str, project_dir):
    # Arrange
    body = _text_body()
    # Act
    resp = _post(project_dir, body)
    # Assert
    assert resp.status_code == 200


def test_post_response_is_ok(pg_schema: str, project_dir):
    # Arrange
    body = _text_body()
    # Act
    data = json.loads(_post(project_dir, body).content)
    # Assert
    assert data["ok"] is True


def test_post_assigns_annotation_id(pg_schema: str, project_dir):
    # Arrange
    body = _text_body()
    # Act
    data = json.loads(_post(project_dir, body).content)
    # Assert
    assert data["annotation_id"]


def test_post_source_ref_is_page_only(pg_schema: str, project_dir):
    # Arrange
    body = _text_body()
    # Act
    data = json.loads(_post(project_dir, body).content)
    # Assert
    assert data["source_ref"] == {"page": 2}


def test_post_invalid_kind_returns_400(project_dir):
    """Validation refuses BEFORE any store is opened — no fixture needed."""
    # Arrange
    body = {"page": 1, "kind": "stroke", "payload": {"text": "x"}}
    # Act
    resp = _post(project_dir, body)
    # Assert
    assert resp.status_code == 400


def test_get_lists_the_persisted_annotation(pg_schema: str, project_dir):
    # Arrange
    _post(project_dir, _text_body("first note"))
    rf = RequestFactory()
    request = rf.get(f"/api/annotations?working_dir={project_dir}")
    # Act
    data = json.loads(views.api_dispatch(request, "api/annotations").content)
    # Assert
    assert data["count"] == 1


def test_get_does_not_see_another_manuscripts_annotation(pg_schema: str, tmp_path):
    """The store is fleet-wide; the project scope is what keeps queues apart."""
    # Arrange
    mine, theirs = str(tmp_path / "mine"), str(tmp_path / "theirs")
    for p in (mine, theirs):
        (Path(p) / "00_shared").mkdir(parents=True)
        contents = Path(p) / "01_manuscript" / "contents"
        contents.mkdir(parents=True)
        (contents / "01_intro.tex").write_text(r"\section{Valid isolated manuscript}")
    foreign_response = _post(theirs, _text_body("not mine"))
    rf = RequestFactory()
    request = rf.get(f"/api/annotations?working_dir={mine}")
    # Act
    data = json.loads(views.api_dispatch(request, "api/annotations").content)
    # Assert
    assert (foreign_response.status_code, data["count"]) == (200, 0)


def test_post_emit_seam_notifies_owning_card(seeded_card: str, project_dir):
    # Arrange
    body = _text_body()
    # Act
    data = json.loads(_post(project_dir, body).content)
    # Assert
    assert data["notified"] is True


def test_post_comment_lands_on_the_card(seeded_card: str, project_dir):
    # Arrange
    from scitex_cards import get_task

    _post(project_dir, _text_body("expand the discussion"))
    # Act
    card = get_task(None, seeded_card)
    texts = " ".join(c.get("text", "") for c in card.get("comments", []))
    # Assert
    assert "expand the discussion" in texts


# --- An unavailable store never fails the editor's page load (M4) ------------
# Without ``pg_schema`` the autouse conftest fixture points the store at a DSN
# that refuses connections: the real "store unreachable" condition.


def _get(project: str):
    request = RequestFactory().get(
        f"/api/annotations?working_dir={project}&doc_type=manuscript"
    )
    return views.api_dispatch(request, "api/annotations")


def test_get_without_a_store_returns_200(project_dir):
    # Arrange
    project = project_dir
    # Act
    resp = _get(project)
    # Assert
    assert resp.status_code == 200


def test_get_without_a_store_lists_nothing(project_dir):
    # Arrange
    project = project_dir
    # Act
    data = json.loads(_get(project).content)
    # Assert
    assert (data["annotations"], data["count"]) == ([], 0)


def test_get_without_a_store_says_it_is_unavailable(project_dir):
    # Arrange
    project = project_dir
    # Act
    data = json.loads(_get(project).content)
    # Assert
    assert (data["available"], data["reason"]) == (
        False,
        "annotation-store-unavailable",
    )


def test_get_with_a_store_says_it_is_available(pg_schema: str, project_dir):
    # Arrange
    project = project_dir
    # Act
    data = json.loads(_get(project).content)
    # Assert
    assert data["available"] is True


def test_post_without_a_store_returns_503(project_dir):
    # Arrange
    body = _text_body()
    # Act
    resp = _post(project_dir, body)
    # Assert
    assert resp.status_code == 503


def test_post_without_a_store_names_the_reason(project_dir):
    # Arrange
    body = _text_body()
    # Act
    data = json.loads(_post(project_dir, body).content)
    # Assert
    assert (data["ok"], data["reason"]) == (False, "annotation-store-unavailable")


# ---- whose comment it is


def _kept_author(project_dir, mode, user=None, **claimed):
    """The author that is kept of a comment ``user`` sends."""
    request = RequestFactory().post(
        "/", json.dumps({**_text_body(), **claimed}), content_type="application/json"
    )
    request.user = user
    project = ProjectState(Path(project_dir))
    with override_settings(SCITEX_APP_MODE=mode):
        handle_add_annotation(request, project)
    [kept] = list_annotations(project=str(project.project_dir))
    return kept["author"]


@pytest.mark.parametrize("claimed", [{}, {"author": "Bob"}])
def test_a_comment_in_a_shared_paper_has_the_name_of_who_sent_it(
    pg_schema: str, project_dir, claimed
):
    # Arrange
    ada = User("ada", "Ada")
    # Act
    kept = _kept_author(project_dir, "hub", ada, **claimed)
    # Assert
    assert kept == "Ada (ada)"


def test_a_mail_address_is_not_kept_as_a_name(pg_schema: str, project_dir):
    # Arrange
    carol = User("carol@example.org")
    # Act
    kept = _kept_author(project_dir, "hub", carol, author="carol@example.org")
    # Assert
    assert kept == ""


def test_on_the_persons_own_computer_nothing_changes(pg_schema: str, project_dir):
    # Arrange
    claimed = {"author": "reviewer-agent"}
    # Act
    kept = _kept_author(project_dir, "standalone", **claimed)
    # Assert
    assert kept == "reviewer-agent"


# ---- papers of several people on one server


def test_a_comment_on_a_shared_server_goes_to_no_card(seeded_card: str, project_dir):
    """Two people may call their paper the same; its name alone finds a card."""
    # Arrange
    request = RequestFactory().post(
        "/", json.dumps(_text_body()), content_type="application/json"
    )
    request.user = User("ada", "Ada")
    # Act
    with override_settings(SCITEX_APP_MODE="hub"):
        response = handle_add_annotation(request, ProjectState(Path(project_dir)))
    # Assert
    assert json.loads(response.content)["notified"] is False
