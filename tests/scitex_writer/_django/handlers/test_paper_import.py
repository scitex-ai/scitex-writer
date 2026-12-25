#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_django/handlers/test_paper_import.py

"""The page asks before a paper replaces anything, and says why a ZIP is refused."""

import io
import json
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory

from scitex_writer._django.handlers.paper_import import handle_import_paper
from scitex_writer._django.services import ProjectState

_INTRO = "01_manuscript/contents/introduction.tex"
_MAIN = (
    "\\documentclass{article}\\title{Shade}\\author{A. Visitor}\\begin{document}"
    "\\section{Introduction} New.\\end{document}"
)


@pytest.fixture
def project(tmp_path):
    workspace = tmp_path / "project" / ".scitex" / "writer"
    (workspace / _INTRO).parent.mkdir(parents=True)
    (workspace / _INTRO).write_text("My own words.")
    return ProjectState(workspace)


def _zip(files) -> bytes:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return stream.getvalue()


def _post(project, data, **fields):
    upload = SimpleUploadedFile("paper.zip", data, "application/zip")
    request = RequestFactory().post("/api/import/paper", {"paper": upload, **fields})
    response = handle_import_paper(request, project)
    return response.status_code, json.loads(response.content)


def test_the_first_request_says_what_would_be_replaced(project):
    # Arrange
    data = _zip({"main.tex": _MAIN})
    # Act
    _status, answer = _post(project, data)
    # Assert
    assert answer["replaced"] == [_INTRO]


def test_the_first_request_replaces_nothing(project):
    # Arrange
    data = _zip({"main.tex": _MAIN})
    # Act
    _post(project, data)
    # Assert
    assert project.files.read_text(_INTRO) == "My own words."


def test_the_agreed_import_is_done(project):
    # Arrange
    data = _zip({"main.tex": _MAIN})
    version = _post(project, data)[1]["version"]
    # Act
    _post(project, data, version=version)
    # Assert
    assert r"\section{Introduction} New." in project.files.read_text(_INTRO)


def test_the_answer_says_where_the_earlier_text_is(project):
    # Arrange
    data = _zip({"main.tex": _MAIN})
    version = _post(project, data)[1]["version"]
    # Act
    _status, answer = _post(project, data, version=version)
    # Assert
    assert answer["kept_in"].startswith(".scitex/writer/archive/before-import-")


def test_a_project_that_changed_is_not_replaced(project):
    # Arrange
    data = _zip({"main.tex": _MAIN})
    version = _post(project, data)[1]["version"]
    project.files.write_text(_INTRO, "Newer words.")
    # Act
    status, answer = _post(project, data, version=version)
    # Assert
    assert (status, answer["code"]) == (409, "project_changed")


def test_nothing_is_brought_in_while_the_pdf_is_made(project):
    # Arrange
    project._compiling = True
    # Act
    status, answer = _post(project, _zip({"main.tex": _MAIN}), version="x")
    # Assert
    assert (status, answer["code"]) == (409, "compiling")


def test_a_refused_zip_is_explained_in_a_sentence(project):
    # Arrange
    data = b"not a zip"
    # Act
    status, answer = _post(project, data)
    # Assert
    assert (status, answer["error"]) == (
        400,
        "This file is not a ZIP, or it is damaged.",
    )


def test_a_request_without_a_file_is_refused(project):
    # Arrange
    request = RequestFactory().post("/api/import/paper")
    # Act
    response = handle_import_paper(request, project)
    # Assert
    assert response.status_code == 400


# EOF
