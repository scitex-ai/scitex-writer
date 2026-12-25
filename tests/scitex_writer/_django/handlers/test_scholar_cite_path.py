"""Scholar Save -> Writer Cite path (project-bibliography contract).

A paper Scholar filed under the user's library collection ``<library>/<slug>/``
appears in the Cite panel, citing it writes its entry into bibliography.bib
(once, keyed deterministically), and no response ever carries a server path.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from django.test import RequestFactory, override_settings
from scitex_sdk.host import ProjectAccess

from scitex_writer._django.handlers.bib import handle_bib_entries
from scitex_writer._django.handlers.scholar import (
    format_bib_entry,
    handle_scholar_add_to_manuscript,
    handle_scholar_enrich,
    handle_scholar_library,
    handle_scholar_status,
    scrub_paths,
)
from scitex_writer._django.services import ProjectState

PAPER_ID = "A1B2C3D4"
DOI = "10.1113/jphysiol.1910.sp001386"

#: Host user home for the hub-mode tests; set per test by the fixture.
_HOME: dict[str, Path] = {}


def user_home_provider(request):
    """A real provider callable in the shape of the hub's plugin_volumes.user_home."""
    return _HOME.get("home")


def _metadata(title="The possible effects of the aggregation", doi=DOI):
    return {
        "metadata": {
            "id": {"doi": doi},
            "basic": {
                "title": title,
                "authors": ["Archibald V. Hill"],
                "year": 1910,
            },
            "publication": {"journal": "J Physiol"},
        }
    }


@pytest.fixture
def hub(tmp_path):
    """A hub user home with a Scholar save filed under project 'first-study'."""
    home = tmp_path / "users" / "alice"
    library = home / ".scitex" / "scholar" / "library"
    master = library / "MASTER" / PAPER_ID
    master.mkdir(parents=True)
    (master / "metadata.json").write_text(json.dumps(_metadata()))
    collection = library / "first-study"
    collection.mkdir()
    os.symlink(f"../MASTER/{PAPER_ID}", collection / PAPER_ID)

    root = home / "proj" / "first-study"
    workspace = root / ".scitex" / "writer"
    bib_dir = workspace / "00_shared" / "bib_files"
    bib_dir.mkdir(parents=True)
    (bib_dir / "bibliography.bib").write_text(
        "@article{student_1908,\n  title = {The probable error of a mean},\n}\n"
    )
    _HOME["home"] = home
    access = ProjectAccess(
        id="alice/first-study", name="first-study", root=root, can_write=True
    )
    yield {"workspace": workspace, "access": access, "home": home}
    _HOME.clear()


def _hub_settings():
    return override_settings(
        SCITEX_APP_MODE="hub",
        SCITEX_USER_HOME_PROVIDER=f"{__name__}.user_home_provider",
    )


def _get(hub, path):
    request = RequestFactory().get(path)
    request.writer_project_access = hub["access"]
    return request


def _post(hub, path, body):
    request = RequestFactory().post(
        path, data=json.dumps(body), content_type="application/json"
    )
    request.writer_project_access = hub["access"]
    return request


def test_saved_scholar_paper_is_listed_in_cite_panel(hub):
    # Arrange
    project = ProjectState(project_dir=hub["workspace"])
    # Act
    with _hub_settings():
        response = handle_bib_entries(_get(hub, "/api/bib/entries"), project)
    # Assert
    assert [e["paper_id"] for e in json.loads(response.content)["scholar_entries"]] == [
        PAPER_ID
    ]


def test_citing_a_saved_paper_writes_its_entry_to_bibliography(hub):
    # Arrange
    project = ProjectState(project_dir=hub["workspace"])
    # Act
    with _hub_settings():
        handle_scholar_add_to_manuscript(
            _post(hub, "/api/scholar/add-to-manuscript", {"paper_id": PAPER_ID}),
            project,
        )
    bib = (hub["workspace"] / "00_shared/bib_files/bibliography.bib").read_text()
    # Assert
    assert "@article{Hill1910," in bib and DOI in bib


def test_a_key_that_differs_only_in_case_is_taken(hub):
    """BibTeX reads hill1910 and Hill1910 as one key and prints one paper."""
    # Arrange
    project = ProjectState(project_dir=hub["workspace"])
    bib = hub["workspace"] / "00_shared/bib_files/bibliography.bib"
    bib.write_text("@article{hill1910,\n  title = {Sleep in mice},\n}\n")
    # Act
    with _hub_settings():
        answer = handle_scholar_add_to_manuscript(
            _post(hub, "/api/scholar/add-to-manuscript", {"paper_id": PAPER_ID}),
            project,
        )
    # Assert
    assert json.loads(answer.content)["citation_key"] == "Hill1910a"


def test_citing_twice_reuses_the_key_without_a_duplicate_entry(hub):
    # Arrange
    project = ProjectState(project_dir=hub["workspace"])
    with _hub_settings():
        handle_scholar_add_to_manuscript(
            _post(hub, "/api/scholar/add-to-manuscript", {"paper_id": PAPER_ID}),
            project,
        )
        # Act
        second = handle_scholar_add_to_manuscript(
            _post(hub, "/api/scholar/add-to-manuscript", {"paper_id": PAPER_ID}),
            project,
        )
    bib = (hub["workspace"] / "00_shared/bib_files/bibliography.bib").read_text()
    # Assert
    assert (json.loads(second.content)["citation_key"], bib.count(DOI)) == (
        "Hill1910",
        1,
    )


def test_cited_paper_leaves_the_saved_in_scholar_group(hub):
    # Arrange
    project = ProjectState(project_dir=hub["workspace"])
    with _hub_settings():
        handle_scholar_add_to_manuscript(
            _post(hub, "/api/scholar/add-to-manuscript", {"paper_id": PAPER_ID}),
            project,
        )
        # Act
        response = handle_bib_entries(_get(hub, "/api/bib/entries"), project)
    # Assert
    assert json.loads(response.content)["scholar_entries"] == []


def test_traversal_paper_id_is_refused(hub):
    # Arrange
    project = ProjectState(project_dir=hub["workspace"])
    body = {"paper_id": "../../../etc"}
    # Act
    with _hub_settings():
        response = handle_scholar_add_to_manuscript(
            _post(hub, "/api/scholar/add-to-manuscript", body), project
        )
    # Assert
    assert response.status_code == 404


def test_hub_library_tab_reads_the_users_library(hub):
    # Arrange
    project = ProjectState(project_dir=hub["workspace"])
    # Act
    with _hub_settings():
        response = handle_scholar_library(_get(hub, "/api/scholar/library"), project)
    # Assert
    assert json.loads(response.content)["count"] == 1


def test_status_never_carries_a_server_path(hub):
    # Arrange
    project = ProjectState(project_dir=hub["workspace"])
    # Act
    with _hub_settings():
        response = handle_scholar_status(_get(hub, "/api/scholar/status"), project)
    # Assert
    assert str(hub["home"]) not in response.content.decode()


def test_status_reports_library_and_project_collection(hub):
    # Arrange
    project = ProjectState(project_dir=hub["workspace"])
    # Act
    with _hub_settings():
        payload = json.loads(
            handle_scholar_status(_get(hub, "/api/scholar/status"), project).content
        )
    # Assert
    assert (
        payload["library_available"],
        payload["project_collection"],
        payload["hosted"],
    ) == (True, True, True)


def test_missing_bibliography_enrich_message_has_no_path(hub):
    # Arrange
    (hub["workspace"] / "00_shared/bib_files/bibliography.bib").unlink()
    project = ProjectState(project_dir=hub["workspace"])
    # Act
    with _hub_settings():
        response = handle_scholar_enrich(_post(hub, "/api/scholar/enrich", {}), project)
    # Assert
    assert "/" not in json.loads(response.content)["log"]


def test_scrub_paths_removes_known_and_unknown_absolute_paths():
    # Arrange
    text = (
        "Error: No such command "
        "'/app/data/users/u/proj/p/.scitex/writer/00_shared/bib_files/bibliography.bib'"
        " (see /opt/other/tool.log)"
    )
    # Act
    scrubbed = scrub_paths(text, [Path("/app/data/users/u/proj/p/.scitex/writer")])
    # Assert
    assert scrubbed == (
        "Error: No such command '00_shared/bib_files/bibliography.bib' (see tool.log)"
    )


def test_bib_entry_escapes_bare_tex_specials():
    # Arrange
    md = _metadata(title="Dose & response: 50% of #1 {unbalanced")
    # Act
    entry = format_bib_entry("Hill1910", md)
    # Assert
    assert r"title   = {Dose \& response: 50\% of \#1 {unbalanced}}" in entry


def test_bib_entry_keeps_volume_issue_and_pages():
    # Arrange
    md = _metadata()
    md["metadata"]["publication"] |= {
        "volume": "533", "issue": "7604", "first_page": "452", "last_page": "454"
    }
    # Act
    entry = format_bib_entry("Hill1910", md)
    # Assert
    assert (
        "  volume  = {533},\n  number  = {7604},\n  pages   = {452--454}" in entry
    )


# EOF
