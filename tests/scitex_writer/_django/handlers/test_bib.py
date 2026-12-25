#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_django/handlers/test_bib.py

"""The .bib files the editor lists are the ones a compile reads."""

import json

from django.test import RequestFactory

from scitex_writer._django.handlers.bib import handle_bib_files
from scitex_writer._django.services import ProjectState


def test_a_bib_file_in_the_main_folder_is_listed(tmp_path):
    # Arrange
    workspace = tmp_path / ".scitex" / "writer"
    workspace.mkdir(parents=True)
    (tmp_path / "references.bib").write_text("@misc{a, title={A}}")
    request = RequestFactory().get("/api/bib/files")
    # Act
    answer = json.loads(handle_bib_files(request, ProjectState(workspace)).content)
    # Assert
    assert [f["path"] for f in answer["files"]] == ["references.bib"]


# EOF
