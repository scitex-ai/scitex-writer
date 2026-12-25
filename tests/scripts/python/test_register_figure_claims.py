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

from register_figure_claims import caption_location, refresh, register  # noqa: E402

FIGURE_ID = "fig_0a1b2c3d"  # figrecipe: a fresh random id per save
LABEL = "fig:01_accuracy"  # the stable claim id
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


@pytest.mark.usefixtures("clew_store")
def test_untracked_figure_is_not_registered(project, inside_project):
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
    assert claims == {LABEL: "2026Y-12M-07D-10h00m00s_fig1"}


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
    assert json.loads(anchors.read_text())["figures"][FIGURE_ID]["claim_id"] == LABEL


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
    assert claims == {LABEL: "2026Y-12M-07D-10h00m00s_fig3"}


@pytest.mark.usefixtures("clew_store")
def test_figure_id_naming_another_claim_leaves_that_claim_alone(
    project, inside_project
):
    # Arrange: the figure's label is already the id of a value claim.
    import scitex_clew as clew

    root, anchors = project
    _without_recipe(anchors)
    clew.start_tracking(
        "2026Y-12M-07D-10h00m00s_fig4", script_path=str(root / "plot.py")
    )
    clew.record_output(root / MEDIA / "01_accuracy.png")
    clew.stop_tracking()
    clew.add_claim(
        str(root / MEDIA / "01_accuracy.tex"),
        "value",
        claim_value="7",
        claim_id=LABEL,
    )
    # Act
    register(anchors, root)
    # Assert
    assert [(c.claim_id, c.claim_type) for c in clew.list_claims(limit=1000)] == [
        (LABEL, "value")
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


def _record_figure(root, session, content=None):
    """A recorded run (re)writes the figure's source image."""
    import scitex_clew as clew

    if content is not None:
        (root / MEDIA / "01_accuracy.png").write_bytes(content)
    clew.start_tracking(session, script_path=str(root / "plot.py"))
    clew.record_output(root / MEDIA / "01_accuracy.png")
    clew.stop_tracking()


def _redraw(anchors, new_id="fig_9f8e7d6c"):
    """figrecipe saved the figure again: same figure, a new random id."""
    payload = json.loads(anchors.read_text())
    payload["figures"][new_id] = payload["figures"].pop(FIGURE_ID)
    payload["figures"][new_id].pop("claim_id", None)
    anchors.write_text(json.dumps(payload))
    return new_id


@pytest.mark.usefixtures("clew_store")
def test_redrawn_figure_keeps_exactly_one_claim(project, inside_project):
    # Arrange: register, then redraw (new random figure id, new bytes).
    import scitex_clew as clew

    root, anchors = project
    _record_figure(root, "2026Y-12M-07D-10h00m00s_fig8")
    register(anchors, root)
    _redraw(anchors)
    _record_figure(root, "2026Y-12M-07D-11h00m00s_fig8", b"\x89PNG\r\n\x1a\n redrawn")
    # Act
    register(anchors, root)
    # Assert
    claims = {
        c.claim_id: c.source_session for c in clew.list_claims(claim_type="figure")
    }
    assert claims == {LABEL: "2026Y-12M-07D-11h00m00s_fig8"}


@pytest.mark.usefixtures("clew_store")
def test_refresh_before_the_compile_takes_the_redrawn_images_run(
    project, inside_project
):
    # Arrange: registered by the last compile, then the figure was redrawn.
    # Nothing has re-registered it yet: the next compile's marks come first.
    import scitex_clew as clew

    root, anchors = project
    _record_figure(root, "2026Y-12M-07D-10h00m00s_fig8")
    register(anchors, root)
    _record_figure(root, "2026Y-12M-07D-11h00m00s_fig8", b"\x89PNG\r\n\x1a\n redrawn")
    # Act
    refresh()
    # Assert
    claims = {
        c.claim_id: c.source_session for c in clew.list_claims(claim_type="figure")
    }
    assert claims == {LABEL: "2026Y-12M-07D-11h00m00s_fig8"}


@pytest.mark.usefixtures("clew_store")
def test_refreshed_figure_claim_no_longer_mismatches_its_image(project, inside_project):
    # Arrange: the stale claim's stored hash is the OLD image's -> a red bar.
    import scitex_clew as clew

    root, anchors = project
    _record_figure(root, "2026Y-12M-07D-10h00m00s_fig8")
    register(anchors, root)
    _record_figure(root, "2026Y-12M-07D-11h00m00s_fig8", b"\x89PNG\r\n\x1a\n redrawn")
    # Act
    refresh()
    # Assert: what `clew export-tex` re-verifies to colour the bar
    assert clew.verify_claim(LABEL)["source_verified"] is True


@pytest.mark.usefixtures("clew_store")
def test_without_refresh_the_redrawn_figure_claim_mismatches(project, inside_project):
    # Arrange: the control for the test above -- the state the marks were
    # computed from before refresh() ran ahead of `clew export-tex`.
    import scitex_clew as clew

    root, anchors = project
    _record_figure(root, "2026Y-12M-07D-10h00m00s_fig8")
    register(anchors, root)
    _record_figure(root, "2026Y-12M-07D-11h00m00s_fig8", b"\x89PNG\r\n\x1a\n redrawn")
    # Act
    result = clew.verify_claim(LABEL)
    # Assert
    assert result["source_verified"] is False


@pytest.mark.usefixtures("clew_store")
def test_refresh_leaves_claims_it_did_not_register_alone(project, inside_project):
    # Arrange: an author's own figure claim on the same image.
    import scitex_clew as clew

    root, _ = project
    _record_figure(root, "2026Y-12M-07D-10h00m00s_fig8")
    clew.add_claim(
        str(root / MEDIA / "01_accuracy.tex"),
        "figure",
        source_file=str(root / MEDIA / "01_accuracy.png"),
        claim_id="author_fig",
    )
    _record_figure(root, "2026Y-12M-07D-11h00m00s_fig8", b"\x89PNG\r\n\x1a\n redrawn")
    # Act
    outcomes = refresh()
    # Assert
    assert outcomes == []


@pytest.mark.usefixtures("clew_store")
def test_redrawn_figure_box_is_under_the_stable_claim_id(project, inside_project):
    # Arrange: a reader frames a figure claim through anchors[<claim id>].
    root, anchors = project
    new_id = _redraw(anchors)
    payload = json.loads(anchors.read_text())
    box = {"page": 1, "bbox": [1, 2, 3, 4], "kind": "figure"}
    payload["anchors"][new_id] = box
    anchors.write_text(json.dumps(payload))
    _record_figure(root, "2026Y-12M-07D-10h00m00s_fig9")
    # Act
    register(anchors, root)
    # Assert
    assert json.loads(anchors.read_text())["anchors"][LABEL] == box


@pytest.mark.usefixtures("clew_store")
def test_stale_random_id_claim_from_an_older_version_is_withdrawn(
    project, inside_project
):
    # Arrange: an older writer registered the figure under figrecipe's id.
    import scitex_clew as clew

    root, anchors = project
    _record_figure(root, "2026Y-12M-07D-10h00m00s_fig10")
    clew.add_claim(
        str(root / MEDIA / "01_accuracy.tex"),
        "figure",
        line_number=3,
        source_file=str(root / MEDIA / "01_accuracy.png"),
        claim_id="fig_deadbeef",
        metadata={"schema": "scitex-writer-figure-claim/v1", "figure_id": "x"},
    )
    # Act
    register(anchors, root)
    # Assert
    assert [c.claim_id for c in clew.list_claims(claim_type="figure")] == [LABEL]


@pytest.mark.usefixtures("clew_store")
def test_figure_claim_registered_by_another_tool_is_never_touched(
    project, inside_project
):
    # Arrange: another tool's figure claim for a different image.
    import scitex_clew as clew

    root, anchors = project
    other = root / "other.png"
    other.write_bytes(b"\x89PNG\r\n\x1a\n other")
    _record_figure(root, "2026Y-12M-07D-10h00m00s_fig11")
    clew.add_claim(
        str(root / MEDIA / "01_accuracy.tex"),
        "figure",
        source_file=str(other),
        claim_id="fig_cafef00d",
        metadata={"schema": "another-tool/v1"},
    )
    # Act
    register(anchors, root)
    # Assert
    assert sorted(c.claim_id for c in clew.list_claims(claim_type="figure")) == [
        LABEL,
        "fig_cafef00d",
    ]


@pytest.mark.usefixtures("clew_store")
def test_another_documents_figure_claims_are_never_withdrawn(project, inside_project):
    # Arrange: the supplementary registered its figure; the manuscript has none.
    import scitex_clew as clew

    root, anchors = project
    _record_figure(root, "2026Y-12M-07D-10h00m00s_fig12")
    supplementary = root / "supplementary.pdf-anchors.json"
    supplementary.write_text(anchors.read_text())
    register(supplementary, root)
    anchors.write_text(json.dumps({"anchors": {}, "figures": {}}))
    # Act
    register(anchors, root)
    # Assert
    assert [c.claim_id for c in clew.list_claims(claim_type="figure")] == [LABEL]


@pytest.mark.usefixtures("clew_store")
def test_removed_figure_claim_is_withdrawn(project, inside_project):
    # Arrange: the figure left the manuscript after it was registered.
    import scitex_clew as clew

    root, anchors = project
    _record_figure(root, "2026Y-12M-07D-10h00m00s_fig13")
    register(anchors, root)
    anchors.write_text(json.dumps({"anchors": {}, "figures": {}}))
    # Act
    register(anchors, root)
    # Assert
    assert [c.claim_id for c in clew.list_claims(claim_type="figure")] == []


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


def _add_figures(root, anchors, session, names=("02_loss", "03_recall")):
    """More figures beside the first; one recorded run wrote them all."""
    import scitex_clew as clew

    payload = json.loads(anchors.read_text())
    first = json.dumps(payload["figures"][FIGURE_ID])
    media = root / MEDIA
    for name in names:
        (media / f"{name}.png").write_bytes(b"\x89PNG\r\n\x1a\n" + name.encode())
        (media / "jpg_for_compilation" / f"{name}.jpg").write_bytes(b"\xff\xd8\xff")
        (media / f"{name}.tex").write_text(
            f"\\caption{{{name}.}}\n\\label{{fig:{name}}}\n", encoding="utf-8"
        )
        payload["figures"][name] = json.loads(first.replace("01_accuracy", name))
    anchors.write_text(json.dumps(payload))
    clew.start_tracking(session, script_path=str(root / "plot.py"))
    for name in ("01_accuracy", *names):
        clew.record_output(media / f"{name}.png")
    clew.stop_tracking()


@pytest.fixture
def claims_json_writes(inside_project, project):
    """Count the writes of claims.json: each one replaces the file (new inode)."""
    root, _ = project
    seen = []

    def look(event, args):
        if event == "os.rename" and active and str(args[1]).endswith("claims.json"):
            seen.append(args[1])

    active = [True]
    sys.addaudithook(look)
    yield seen
    active.clear()


@pytest.mark.usefixtures("clew_store")
def test_three_figures_write_claims_json_once(project, claims_json_writes):
    # Arrange
    root, anchors = project
    _add_figures(root, anchors, "2026Y-12M-07D-10h00m00s_once")
    claims_json_writes.clear()
    # Act
    register(anchors, root)
    # Assert
    assert len(claims_json_writes) == 1


@pytest.mark.usefixtures("clew_store")
def test_refreshing_three_figures_writes_claims_json_once(project, claims_json_writes):
    # Arrange
    root, anchors = project
    _add_figures(root, anchors, "2026Y-12M-07D-10h00m00s_refresh_once")
    register(anchors, root)
    claims_json_writes.clear()
    # Act
    refresh()
    # Assert
    assert len(claims_json_writes) == 1


@pytest.mark.usefixtures("clew_store")
def test_every_figure_is_in_the_one_claims_json(project, inside_project):
    # Arrange
    import scitex_clew as clew

    root, anchors = project
    _add_figures(root, anchors, "2026Y-12M-07D-10h00m00s_all")
    # Act
    register(anchors, root)
    # Assert
    exported = Path(clew.export_claims_json()).read_text(encoding="utf-8")
    assert all(f"fig:{n}" in exported for n in ("01_accuracy", "02_loss", "03_recall"))


@pytest.mark.usefixtures("clew_store")
def test_a_claims_json_that_cannot_be_written_stops_nothing(
    project, inside_project, capfd
):
    # Arrange: a folder stands where the file belongs
    root, anchors = project
    _add_figures(root, anchors, "2026Y-12M-07D-10h00m00s_no_export")
    target = root / ".scitex" / "clew" / "runtime" / "claims.json"
    target.unlink(missing_ok=True)
    (target / "in_the_way").mkdir(parents=True)
    # Act
    outcomes = register(anchors, root)
    # Assert
    said = "claims.json was not updated" in capfd.readouterr().err
    assert (said, sum("registered as" in o for _, o in outcomes)) == (True, 3)

