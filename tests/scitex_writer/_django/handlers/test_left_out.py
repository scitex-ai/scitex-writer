"""The editor asks which sections are not in the PDF yet."""

from __future__ import annotations

import json

from django.test import RequestFactory

from scitex_writer._django.handlers.left_out import handle_left_out
from scitex_writer._django.services import ProjectState


def test_an_unwritten_section_is_answered_with_its_file(tmp_path):
    # Arrange
    (tmp_path / "01_manuscript").mkdir()
    (tmp_path / "01_manuscript" / "base.tex").write_text(
        "\\documentclass{article}\n\\begin{document}\n"
        "\\section{Results}\n% to do\n\\end{document}\n"
    )
    request = RequestFactory().get("/api/left-out?doc_type=manuscript")
    # Act
    response = handle_left_out(request, ProjectState(project_dir=tmp_path))
    # Assert
    assert [row["title"] for row in json.loads(response.content)["sections"]] == [
        "Results"
    ]


# EOF
