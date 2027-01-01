"""The editor reads and writes files inside the project.

Real workspaces with real links, real requests to the handlers; no mocks. The
test settings make this a serving process, as in a host.
"""

from __future__ import annotations

import json
import os
import shutil
from types import SimpleNamespace

import pytest

pytest.importorskip("django")

from django.http import Http404
from django.test import RequestFactory, override_settings

from scitex_sdk.file_versions import file_version
from scitex_writer._compile._confine import engine_base_env, sources_confined
from scitex_writer._compile._event_log import read_events, record_event
from scitex_writer._django.handlers.bib import handle_bib_files
from scitex_writer._django.handlers.compile import handle_pdf
from scitex_writer._django.handlers.claim_source import handle_claim_sources
from scitex_writer._django.handlers.files import (
    handle_file,
    handle_list_files,
    handle_sections,
)
from scitex_writer._django.handlers.media import (
    handle_add_project_figure,
    handle_figures,
    handle_project_figures,
    handle_tables,
    handle_thumbnail,
)
from scitex_writer._django.handlers.scholar import key_for_doi
from scitex_writer._django.handlers.viewer import handle_claims_metadata, handle_dag
from scitex_writer._django.services import ProjectState
from scitex_writer._mcp.handlers._claim_no_store import registered_in_export
from scitex_writer._mcp.handlers._claim_paths import (
    OutsideProjectError,
    resolve_output_file,
)
from scitex_writer._mcp.handlers._claim_store import write_export
from scitex_writer._utils._workspace_files import AccessError, WorkspaceFiles

BIB = "@article{Other2020,\n  doi = {10.1/other},\n}\n"
MEDIA = "01_manuscript/contents/figures/caption_and_media"


@pytest.fixture
def workspace(tmp_path):
    root = tmp_path.resolve() / "project" / ".scitex" / "writer"
    for folder in ("00_shared/bib_files", MEDIA):
        (root / folder).mkdir(parents=True)
    return root


@pytest.fixture
def other(tmp_path):
    """Another project's folder."""
    folder = tmp_path.resolve() / "other"
    folder.mkdir()
    (folder / "refs.bib").write_text(BIB)
    (folder / "figure.png").write_bytes(b"not mine")
    return folder


def get(handler, workspace, **query):
    return handler(RequestFactory().get("/", query), ProjectState(workspace))


def post(handler, workspace, body):
    request = RequestFactory().post(
        "/", json.dumps(body), content_type="application/json"
    )
    return handler(request, ProjectState(workspace))


def put_link(place, target):
    """A link at ``place``, whatever folder was there before."""
    shutil.rmtree(place, ignore_errors=True)
    place.parent.mkdir(parents=True, exist_ok=True)
    place.symlink_to(target)


def names(folder):
    return sorted(path.name for path in folder.iterdir())


# ---- the bibliography


def test_a_bib_file_of_another_project_is_not_listed(workspace, other):
    # Arrange
    (workspace / "00_shared/bib_files/refs.bib").symlink_to(other / "refs.bib")
    # Act
    listed = json.loads(get(handle_bib_files, workspace).content)
    # Assert
    assert listed["files"] == []


def test_a_bib_file_linked_inside_the_project_is_listed(workspace):
    # Arrange
    (workspace.parents[1] / "refs.bib").write_text(BIB)
    (workspace / "00_shared/bib_files/refs.bib").symlink_to("../../../../refs.bib")
    # Act
    listed = json.loads(get(handle_bib_files, workspace).content)
    # Assert
    assert [row["name"] for row in listed["files"]] == ["refs.bib"]


def test_a_doi_is_not_looked_up_in_another_project(workspace, other):
    # Arrange
    (workspace / "00_shared/bib_files/refs.bib").symlink_to(other / "refs.bib")
    # Act
    key = key_for_doi(WorkspaceFiles(workspace), "10.1/other")
    # Assert
    assert key is None


def test_the_bibliography_is_not_written_through_a_link(workspace, other):
    # Arrange
    target = other / "refs.bib"
    (workspace / "00_shared/bib_files/bibliography.bib").symlink_to(target)
    # Act
    try:
        WorkspaceFiles(workspace).append_text(
            "00_shared/bib_files/bibliography.bib", "@article{Mine,}\n"
        )
    except AccessError:
        pass
    # Assert
    assert target.read_text() == BIB


# ---- files and the PDF


@pytest.mark.parametrize("body", [None, {"path": "notes.tex", "content": "mine"}])
def test_the_editor_refuses_a_file_outside_the_workspace(workspace, other, body):
    # Arrange
    (workspace / "notes.tex").symlink_to(other / "refs.bib")
    # Act
    response = (
        get(handle_file, workspace, path="notes.tex")
        if body is None
        else post(handle_file, workspace, body)
    )
    # Assert
    assert (response.status_code, (other / "refs.bib").read_text()) == (403, BIB)


def test_the_editor_saves_through_a_link_inside_the_workspace(workspace):
    # Arrange
    (workspace / "00_shared/title.tex").write_text("old")
    link = workspace / "01_manuscript/contents/title.tex"
    link.symlink_to("../../00_shared/title.tex")
    body = {
        "path": "01_manuscript/contents/title.tex",
        "content": "new",
        "version": file_version(b"old"),
    }
    # Act
    post(handle_file, workspace, body)
    # Assert
    assert (link.is_symlink(), (workspace / "00_shared/title.tex").read_text()) == (
        True,
        "new",
    )


def test_a_pdf_of_another_project_is_not_served(workspace, other):
    # Arrange
    (workspace / "01_manuscript/manuscript.pdf").symlink_to(other / "refs.bib")
    # Act
    # Assert
    with pytest.raises(AccessError):
        get(handle_pdf, workspace)


def test_the_compiled_pdf_is_served(workspace):
    # Arrange
    (workspace / "01_manuscript/manuscript.pdf").write_bytes(b"%PDF-1.4 mine")
    # Act
    served = b"".join(get(handle_pdf, workspace).streaming_content)
    # Assert
    assert served == b"%PDF-1.4 mine"


# ---- lists

CONTENTS = "01_manuscript/contents"
LISTS = [
    (handle_bib_files, "00_shared/bib_files"),
    (handle_sections, CONTENTS),
    (handle_figures, MEDIA),
    (handle_tables, f"{CONTENTS}/tables/caption_and_media"),
    (handle_list_files, CONTENTS),
    (handle_list_files, "notes"),
    (handle_project_figures, MEDIA),
    (handle_project_figures, "../../figures"),
    (handle_claim_sources, "../../data"),
]


@pytest.mark.parametrize(
    "handler, folder", LISTS, ids=[f"{h.__name__}-{f}" for h, f in LISTS]
)
def test_a_linked_folder_lists_no_name_of_another_project(
    workspace, other, handler, folder
):
    # Arrange
    for name in ("their-text.tex", "their-refs.bib", "their-plot.png", "their-n.csv"):
        (other / name).write_text("\\label{fig:their-label}")
    put_link(workspace / folder, other)
    # Act
    with override_settings(SCITEX_APP_MODE="hub"):
        listed = get(handler, workspace).content.decode()
    # Assert
    assert "their-" not in listed


def test_a_linked_media_subfolder_adds_no_name_of_another_project(workspace, other):
    # Arrange
    (workspace / MEDIA / "01_plot.tex").write_text("\\label{fig:plot}")
    (other / "01_plot.their-kind.png").write_bytes(b"")
    (workspace / MEDIA / "jpg_for_compilation").symlink_to(other)
    # Act
    rows = json.loads(get(handle_figures, workspace).content)["figures"]
    # Assert
    assert [row["media_path"] for row in rows] == [None]


def test_a_folder_linked_inside_the_project_is_listed(workspace):
    # Arrange
    texts = workspace.parents[1] / "paper-text"
    texts.mkdir()
    (texts / "methods.tex").write_text("Methods")
    shutil.rmtree(workspace / CONTENTS)
    (workspace / CONTENTS).symlink_to(texts)
    # Act
    rows = json.loads(get(handle_sections, workspace).content)["sections"]
    # Assert
    assert rows == [
        {
            "name": "methods",
            "path": f"{CONTENTS}/methods.tex",
            "filename": "methods.tex",
            "length": {"words": 1, "characters": 7},
        }
    ]


# ---- logs, claims


def test_a_claims_export_of_another_project_counts_no_claims(workspace, other):
    # Arrange
    (other / "claims.json").write_text(json.dumps({"claims": {"their-claim": {}}}))
    (workspace / "00_shared/claims.json").symlink_to(other / "claims.json")
    # Act
    counted = registered_in_export(workspace)
    # Assert
    assert counted == 0


def test_the_event_log_is_not_written_through_a_link(workspace, other):
    # Arrange
    (workspace / "logs").symlink_to(other)
    before = names(other)
    # Act
    record = record_event(
        workspace, "attempt", doc_type="manuscript", entry_point="django"
    )
    # Assert
    assert (names(other), "log_write_error" in record) == (before, True)


def test_the_event_log_is_read_back(workspace):
    # Arrange
    record_event(workspace, "attempt", doc_type="manuscript", entry_point="django")
    # Act
    kinds = [event["kind"] for event in read_events(workspace)]
    # Assert
    assert kinds == ["attempt"]


def test_the_claims_export_is_not_written_through_a_link(workspace, other):
    # Arrange
    (workspace / "00_shared/claims.json").symlink_to(other / "refs.bib")
    # Act
    try:
        write_export(workspace, {})
    except AccessError:
        pass
    # Assert
    assert (other / "refs.bib").read_text() == BIB


@pytest.mark.parametrize("name", ["/etc/hostname", "../other/refs.bib", "linked.csv"])
def test_a_claims_source_is_a_file_of_the_project(workspace, other, name):
    # Arrange
    (workspace.parents[1] / "linked.csv").symlink_to(other / "refs.bib")
    # Act
    # Assert
    with override_settings(SCITEX_APP_MODE="hub"):
        with pytest.raises(OutsideProjectError):
            resolve_output_file(workspace, name)


def test_the_script_engine_keeps_the_hosts_rule_for_sources():
    # Arrange
    # Act
    with override_settings(SCITEX_APP_MODE="hub"):
        env = engine_base_env()
    # Assert
    assert sources_confined(env) is True


def test_a_local_editors_claim_may_name_a_file_elsewhere(workspace, other):
    # Arrange
    source = other / "refs.bib"
    # Act
    with override_settings(SCITEX_APP_MODE="standalone"):
        found = resolve_output_file(workspace, str(source))
    # Assert
    assert found == source


def test_a_claims_source_at_the_project_root_is_found(workspace):
    # Arrange
    source = workspace.parents[1] / "result.csv"
    source.write_text("n\n1\n")
    # Act
    with override_settings(SCITEX_APP_MODE="hub"):
        found = resolve_output_file(workspace, "result.csv")
    # Assert
    assert found == source


# ---- the viewer reads the project's own claims


@pytest.mark.parametrize(
    "handler, query",
    [(handle_claims_metadata, {}), (handle_dag, {"claim": "acc"})],
    ids=["claims-metadata", "dag"],
)
def test_the_viewer_never_asks_the_servers_store(workspace, handler, query):
    # Arrange: tests/conftest.py makes the process's own store unreachable, so
    # an answer that says so has asked it.
    request = RequestFactory().get("/", query)
    # A host that authorized the project and has no claim store for it.
    request.writer_project_access = SimpleNamespace(id="owned", root=workspace)
    # Act
    answer = json.loads(handler(request, ProjectState(workspace)).content)
    # Assert
    assert (answer["success"], "unreachable" in answer["error"]) == (False, False)


# ---- figures


def _figure(workspace, color="red"):
    from PIL import Image

    image = workspace.parents[1] / "figures" / "plot.png"
    image.parent.mkdir(exist_ok=True)
    Image.new("RGB", (20, 20), color).save(image)
    return image


def test_a_project_figure_is_linked_into_the_manuscript(workspace):
    # Arrange
    image = _figure(workspace)
    # Act
    response = post(handle_add_project_figure, workspace, {"path": "figures/plot.png"})
    # Assert
    added = workspace / json.loads(response.content)["image_path"]
    assert (added.is_symlink(), added.resolve()) == (True, image)


def test_a_linked_project_figure_has_a_thumbnail(workspace):
    # Arrange
    _figure(workspace)
    post(handle_add_project_figure, workspace, {"path": "figures/plot.png"})
    rows = json.loads(get(handle_figures, workspace).content)["figures"]
    # Act
    response = get(handle_thumbnail, workspace, path=rows[0]["media_path"])
    # Assert
    assert b"".join(response.streaming_content).startswith(b"\x89PNG")


def test_adding_a_figure_again_replaces_its_link(workspace):
    # Arrange
    _figure(workspace)
    post(handle_add_project_figure, workspace, {"path": "figures/plot.png"})
    (workspace / MEDIA / "jpg_for_compilation").mkdir()
    (workspace / MEDIA / "jpg_for_compilation/01_plot.jpg").write_bytes(b"old")
    # Act
    post(handle_add_project_figure, workspace, {"path": "figures/plot.png"})
    # Assert
    assert (
        names(workspace / MEDIA),
        names(workspace / MEDIA / "jpg_for_compilation"),
    ) == (["01_plot.png", "01_plot.tex", "jpg_for_compilation"], [])


def test_a_figure_is_not_added_to_a_folder_of_another_project(workspace, other):
    # Arrange
    _figure(workspace)
    os.rmdir(workspace / MEDIA)
    (workspace / MEDIA).symlink_to(other)
    before = names(other)
    # Act
    try:
        post(handle_add_project_figure, workspace, {"path": "figures/plot.png"})
    except AccessError:
        pass
    # Assert
    assert names(other) == before


def test_thumbnails_are_not_written_through_a_link(workspace, other):
    # Arrange
    _figure(workspace)
    (workspace / "00_shared/thumbnails").symlink_to(other)
    before = names(other)
    # Act
    try:
        get(handle_thumbnail, workspace, path="figures/plot.png", scope="project")
    except Http404:
        pass
    # Assert
    assert names(other) == before


# EOF


def test_the_title_and_the_authors_stand_first(workspace):
    # Arrange
    (workspace / "00_shared").mkdir(exist_ok=True)
    for name in ("title.tex", "authors.tex"):
        (workspace / "00_shared" / name).write_text("x")
    # Act
    rows = json.loads(get(handle_sections, workspace).content)["sections"]
    # Assert
    assert [row["path"] for row in rows[:2]] == [
        "00_shared/title.tex",
        "00_shared/authors.tex",
    ]
