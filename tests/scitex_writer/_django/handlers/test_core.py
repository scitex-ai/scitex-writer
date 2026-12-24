"""The project the editor names, and that the handlers import cleanly."""

import importlib
import json

import pytest
from django.test import RequestFactory
from scitex_sdk.host import ProjectAccess

from scitex_writer._django.handlers.compile import WHOLE_PDFS
from scitex_writer._django.handlers.core import handle_project_info
from scitex_writer._django.services import ProjectState


def test_module_exposes_handle_ping():
    # Arrange
    # Act
    module = importlib.import_module("scitex_writer._django.handlers.core")
    # Assert
    assert hasattr(module, "handle_ping")


def _named(workspace, access=None):
    workspace.mkdir(parents=True, exist_ok=True)
    request = RequestFactory().get("/api/project-info")
    if access is not None:
        request.writer_project_access = access
    response = handle_project_info(request, ProjectState(project_dir=workspace))
    return json.loads(response.content)["project_name"]


def test_the_hosts_name_of_the_project_is_shown(tmp_path):
    # Arrange
    root = tmp_path / "p17"
    access = ProjectAccess(id="17", name="Sleep in mice", root=root)
    # Act
    name = _named(root / ".scitex" / "writer", access)
    # Assert
    assert name == "Sleep in mice"


@pytest.mark.parametrize("workspace", ["mice/.scitex/writer", "mice"])
def test_without_a_host_the_projects_folder_is_shown(tmp_path, workspace):
    # Arrange
    folder = tmp_path / workspace
    # Act
    name = _named(folder)
    # Assert
    assert name == "mice"


@pytest.mark.parametrize("made", [[], ["manuscript"], ["manuscript", "revision"]])
def test_the_whole_pdfs_made_before_are_named(tmp_path, made):
    # Arrange
    for name in made:
        pdf = tmp_path / WHOLE_PDFS[name]
        pdf.parent.mkdir(parents=True)
        pdf.write_bytes(b"%PDF-1.5")
    request = RequestFactory().get("/api/project-info")
    # Act
    response = handle_project_info(request, ProjectState(project_dir=tmp_path))
    # Assert
    assert json.loads(response.content)["whole_pdfs"] == made
