#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: scripts/python/register_figure_claims.py
#
# THE GAP THIS CLOSES. A Live Paper bundle frames a figure only through a
# figure claim whose claim_id has an anchor; the anchors file keys figures by
# figrecipe's figure id. The compile now registers that claim in Clew under the
# same id, linked to the run that produced the image -- and only when Clew
# knows that run, so no claim without lineage is left behind.
#
# No mocks: a real scitex-clew store on the throwaway schema (clew_store), a
# real recorded run (start_tracking / record_output), real files.

import json
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from register_figure_claims import caption_location, register  # noqa: E402

FIGURE_ID = "fig_0a1b2c3d"
MEDIA = "01_manuscript/contents/figures/caption_and_media"


@pytest.fixture
def project(tmp_path):
    """A writer project with one figrecipe figure and its anchors file."""
    (tmp_path / ".git").mkdir()
    media = tmp_path / MEDIA
    (media / "jpg_for_compilation").mkdir(parents=True)
    (media / "01_accuracy.png").write_bytes(b"\x89PNG\r\n\x1a\n accuracy")
    (media / "jpg_for_compilation" / "01_accuracy.jpg").write_bytes(b"\xff\xd8\xff")
    (media / "01_accuracy.tex").write_text(
        "%% caption\n\\caption{Accuracy.}\n\\label{fig:01_accuracy}\n", encoding="utf-8"
    )
    anchors = tmp_path / "manuscript.pdf-anchors.json"
    figure = {
        "page": 1,
        "bbox": [1, 2, 3, 4],
        "image": f"{MEDIA}/jpg_for_compilation/01_accuracy.jpg",
        "source_image": f"{MEDIA}/01_accuracy.png",
        "recipe": f"{MEDIA}/01_accuracy.yaml",
        "label": "fig:01_accuracy",
        "figrecipe": True,
        "clew_tracked": True,
    }
    anchors.write_text(
        json.dumps(
            {"pdf_sha256": "0" * 64, "anchors": {}, "figures": {FIGURE_ID: figure}}
        )
    )
    return tmp_path, anchors


def test_caption_location_is_the_label_line(project):
    # Arrange
    root, anchors = project
    figure = json.loads(anchors.read_text())["figures"][FIGURE_ID]
    # Act
    where, line = caption_location(figure, root)
    # Assert
    assert (where.name, line) == ("01_accuracy.tex", 3)


def test_untracked_figure_is_not_registered(project):
    # Arrange
    root, anchors = project
    payload = json.loads(anchors.read_text())
    payload["figures"][FIGURE_ID]["clew_tracked"] = False
    anchors.write_text(json.dumps(payload))
    # Act
    outcomes = register(anchors, root)
    # Assert
    assert outcomes == []


@pytest.mark.usefixtures("clew_store")
def test_figure_without_a_producing_run_leaves_no_claim(project, inside_project):
    # Arrange
    import scitex_clew as clew

    root, anchors = project
    # Act
    register(anchors, root)
    # Assert
    assert [c.claim_id for c in clew.list_claims(claim_type="figure")] == []


@pytest.mark.usefixtures("clew_store")
def test_figure_from_a_recorded_run_is_registered_with_its_session(
    project, inside_project
):
    # Arrange
    import scitex_clew as clew

    root, anchors = project
    clew.start_tracking(
        "2026Y-12M-07D-10h00m00s_fig1", script_path=str(root / "plot.py")
    )
    clew.record_output(root / MEDIA / "01_accuracy.png")
    clew.stop_tracking()
    # Act
    register(anchors, root)
    # Assert
    claims = {
        c.claim_id: c.source_session for c in clew.list_claims(claim_type="figure")
    }
    assert claims == {FIGURE_ID: "2026Y-12M-07D-10h00m00s_fig1"}


@pytest.mark.usefixtures("clew_store")
def test_registered_claim_id_is_written_back(project, inside_project):
    # Arrange
    import scitex_clew as clew

    root, anchors = project
    clew.start_tracking(
        "2026Y-12M-07D-10h00m00s_fig2", script_path=str(root / "plot.py")
    )
    clew.record_output(root / MEDIA / "01_accuracy.png")
    clew.stop_tracking()
    # Act
    register(anchors, root)
    # Assert
    assert (
        json.loads(anchors.read_text())["figures"][FIGURE_ID]["claim_id"] == FIGURE_ID
    )


def _without_recipe(anchors, figure_id="01_accuracy"):
    """Re-key the anchors' figure as one without a recipe (keyed by its stem)."""
    payload = json.loads(anchors.read_text())
    figure = payload["figures"].pop(FIGURE_ID)
    for key in ("recipe", "clew_tracked"):
        figure.pop(key)
    figure["figrecipe"] = False
    payload["figures"][figure_id] = figure
    anchors.write_text(json.dumps(payload))
    return figure_id


@pytest.mark.usefixtures("clew_store")
def test_figure_without_recipe_from_a_recorded_run_is_registered(
    project, inside_project
):
    # Arrange: e.g. a composed figure the script cropped and saved itself.
    import scitex_clew as clew

    root, anchors = project
    figure_id = _without_recipe(anchors)
    clew.start_tracking(
        "2026Y-12M-07D-10h00m00s_fig3", script_path=str(root / "plot.py")
    )
    clew.record_output(root / MEDIA / "01_accuracy.png")
    clew.stop_tracking()
    # Act
    register(anchors, root)
    # Assert
    claims = {
        c.claim_id: c.source_session for c in clew.list_claims(claim_type="figure")
    }
    assert claims == {figure_id: "2026Y-12M-07D-10h00m00s_fig3"}


@pytest.mark.usefixtures("clew_store")
def test_figure_id_naming_another_claim_leaves_that_claim_alone(
    project, inside_project
):
    # Arrange: the figure's stem is already the id of a value claim.
    import scitex_clew as clew

    root, anchors = project
    figure_id = _without_recipe(anchors)
    clew.start_tracking(
        "2026Y-12M-07D-10h00m00s_fig4", script_path=str(root / "plot.py")
    )
    clew.record_output(root / MEDIA / "01_accuracy.png")
    clew.stop_tracking()
    clew.add_claim(
        str(root / MEDIA / "01_accuracy.tex"),
        "value",
        claim_value="7",
        claim_id=figure_id,
    )
    # Act
    register(anchors, root)
    # Assert
    assert [(c.claim_id, c.claim_type) for c in clew.list_claims(limit=1000)] == [
        (figure_id, "value")
    ]


def _record_and_claim_as_author(root, session, author_id="01_overview"):
    """A recorded run wrote the figure; the author registered it as *author_id*."""
    import scitex_clew as clew

    clew.start_tracking(session, script_path=str(root / "plot.py"))
    clew.record_output(root / MEDIA / "01_accuracy.png")
    clew.stop_tracking()
    clew.add_claim(
        str(root / MEDIA / "01_accuracy.tex"),
        "figure",
        line_number=3,
        claim_value="\\ref{fig:01_accuracy}",
        source_file=str(root / MEDIA / "01_accuracy.png"),
        claim_id=author_id,
    )
    return author_id


@pytest.mark.usefixtures("clew_store")
def test_figure_the_author_already_claimed_gets_no_second_claim(
    project, inside_project
):
    # Arrange: two figure claims for one image make the Live Paper bundle
    # export refuse both, so the author's own claim must stay the only one.
    import scitex_clew as clew

    root, anchors = project
    author_id = _record_and_claim_as_author(root, "2026Y-12M-07D-10h00m00s_fig5")
    # Act
    register(anchors, root)
    # Assert
    assert [c.claim_id for c in clew.list_claims(claim_type="figure")] == [author_id]


@pytest.mark.usefixtures("clew_store")
def test_author_claim_receives_the_figure_box(project, inside_project):
    # Arrange: a reader frames a figure claim through anchors[<claim id>].
    root, anchors = project
    payload = json.loads(anchors.read_text())
    box = {"page": 1, "bbox": [1, 2, 3, 4], "kind": "figure"}
    payload["anchors"][FIGURE_ID] = box
    anchors.write_text(json.dumps(payload))
    author_id = _record_and_claim_as_author(root, "2026Y-12M-07D-10h00m00s_fig6")
    # Act
    register(anchors, root)
    # Assert
    written = json.loads(anchors.read_text())
    assert (
        written["anchors"][author_id],
        written["figures"][FIGURE_ID]["claim_id"],
    ) == (
        box,
        author_id,
    )


@pytest.mark.usefixtures("clew_store")
def test_earlier_duplicate_registered_by_the_compile_is_withdrawn(
    project, inside_project
):
    # Arrange: a compile before this fix registered the figure id as well.
    import scitex_clew as clew

    root, anchors = project
    clew.start_tracking(
        "2026Y-12M-07D-10h00m00s_fig7", script_path=str(root / "plot.py")
    )
    clew.record_output(root / MEDIA / "01_accuracy.png")
    clew.stop_tracking()
    register(anchors, root)
    clew.add_claim(
        str(root / MEDIA / "01_accuracy.tex"),
        "figure",
        line_number=3,
        claim_value="\\ref{fig:01_accuracy}",
        source_file=str(root / MEDIA / "01_accuracy.png"),
        claim_id="01_overview",
    )
    # Act
    register(anchors, root)
    # Assert
    assert [c.claim_id for c in clew.list_claims(claim_type="figure")] == [
        "01_overview"
    ]


@pytest.fixture
def inside_project(project):
    """Run inside the project (clew resolves its project from the cwd)."""
    import os

    root, _anchors = project
    before = Path.cwd()
    os.chdir(root)
    try:
        yield root
    finally:
        os.chdir(before)
