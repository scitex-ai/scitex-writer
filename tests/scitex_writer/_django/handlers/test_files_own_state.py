"""What the Writer keeps for itself in a paper is not read or written as a file of it.

The state of a shared text holds deleted words too.
"""

import json

import pytest
from django.test import RequestFactory

from scitex_writer._django.handlers.files import handle_file
from scitex_writer._django.services import ProjectState

STATE = "runtime/.together/section.tex.room"
SECTION = "01_manuscript/contents/introduction.tex"


@pytest.fixture
def paper(tmp_path):
    for name in (STATE, SECTION):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("Deleted long ago.")
    (tmp_path / "01_manuscript/link").symlink_to(tmp_path / "runtime/.together")
    yield ProjectState(project_dir=tmp_path)


def _read(paper, path):
    return handle_file(RequestFactory().get("/api/file", {"path": path}), paper)


def _write(paper, path):
    data = json.dumps({"path": path, "content": "New."})
    kind = "application/json"
    return handle_file(RequestFactory().post("/api/file", data, content_type=kind), paper)


@pytest.mark.parametrize("ask", [_read, _write])
@pytest.mark.parametrize(
    "path",
    [
        STATE,
        f"./{STATE}",
        f"01_manuscript/../{STATE}",
        "01_manuscript/link/section.tex.room",
        "runtime/.comments/comments.json",
    ],
)
def test_the_state_of_a_shared_text_is_closed(paper, ask, path):
    # Arrange
    way = path
    # Act
    answer = ask(paper, way)
    # Assert
    assert answer.status_code == 403


def test_a_section_is_open_as_before(paper):
    # Arrange
    way = SECTION
    # Act
    answer = _read(paper, way)
    # Assert
    assert json.loads(answer.content)["content"] == "Deleted long ago."
