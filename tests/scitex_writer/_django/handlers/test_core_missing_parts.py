"""The editor is told what the server lacks for this paper."""

import json
import os

import pytest
from django.test import RequestFactory

from scitex_writer._django.handlers.core import handle_project_info
from scitex_writer._django.services import ProjectState


@pytest.fixture
def machine_without_a_font(tmp_path):
    """Programs that answer nothing: TeX is there, a font is not."""
    tools = tmp_path / "bin"
    tools.mkdir()
    for tool in ("latexmk", "pdflatex", "bibtex", "xelatex", "fc-list", "kpsewhich"):
        (tools / tool).write_text("#!/bin/sh\n")
        (tools / tool).chmod(0o755)
    before = os.environ["PATH"]
    os.environ["PATH"] = f"{tools}:/usr/bin:/bin"
    yield
    os.environ["PATH"] = before


@pytest.mark.parametrize(
    ("text", "keys"), [("Only English.", []), ("焼結した。", ["letters"])]
)
def test_the_editor_is_told_only_what_this_paper_needs(
    tmp_path, machine_without_a_font, text, keys
):
    # Arrange
    contents = tmp_path / "paper" / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "introduction.tex").write_text(text, encoding="utf-8")
    request = RequestFactory().get("/api/project-info")
    # Act
    answer = handle_project_info(request, ProjectState(tmp_path / "paper"))
    # Assert
    assert [p["key"] for p in json.loads(answer.content)["missing_parts"]] == keys


# EOF
