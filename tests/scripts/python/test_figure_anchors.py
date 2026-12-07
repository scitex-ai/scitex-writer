#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: scripts/python/_figure_anchors.py (+ emit_claim_anchors figures)
#
# THE GAP THIS CLOSES. A Live Paper reader frames a figure only when the
# bundle's anchors file says where the figure is printed, under the id its
# figure claim uses. Writer recorded \vclaim positions only, so no figure was
# ever framed. The flattener now injects a recorder around \Ginclude@graphics;
# emit_claim_anchors.py turns its .aux records into ``figures`` keyed by
# figrecipe's recipe id (the id figrecipe writes beside every saved image),
# plus a ``kind: "figure"`` anchor under the same id.
#
# No mocks: .aux text in the exact record format, recipe files as figrecipe
# writes them (and, when figrecipe is installed, a figure it really saved).

import json
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from _figure_anchors import (  # noqa: E402
    RECORDER_TEX,
    SP_PER_BP,
    build_figures,
    describe_figure,
    inject_recorder,
    parse_records,
)
from emit_claim_anchors import add_figures, emit  # noqa: E402

FIGURE_ID = "fig_b49ab5aa"
RECIPE = (
    f"figrecipe: '1.0'\nid: {FIGURE_ID}\nfigure:\n  dpi: 100\n  clew_tracked: true\n"
)


def _sp(bp):
    return round(bp * SP_PER_BP)


def _record(file, n=1, page=2, x=72.0, y=400.0, wd=300.0, ht=200.0, dp=0.0):
    return (
        f"\\v@figpos{{{file}}}{{{n}}}{{{page}}}{{{_sp(x)}}}{{{_sp(y)}}}"
        f"{{{wd}pt}}{{{ht}pt}}{{{dp}pt}}\n"
    )


@pytest.fixture
def writer_figure(tmp_path):
    """A scitex-writer media dir: source PNG + recipe, its JPG copy, a caption."""
    media = tmp_path / "01_manuscript" / "contents" / "figures" / "caption_and_media"
    (media / "jpg_for_compilation").mkdir(parents=True)
    (media / "01_accuracy.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (media / "01_accuracy.yaml").write_text(RECIPE, encoding="utf-8")
    (media / "jpg_for_compilation" / "01_accuracy.jpg").write_bytes(b"\xff\xd8\xff")
    (media / "01_accuracy.tex").write_text(
        "\\caption{Accuracy.}\n\\label{fig:01_accuracy}\n", encoding="utf-8"
    )
    return (
        tmp_path,
        "./01_manuscript/contents/figures/caption_and_media/jpg_for_compilation/01_accuracy",
    )


# ---------------------------------------------------------------- records


def test_record_becomes_box_above_baseline():
    # Arrange
    aux = _record("a.png", x=72.0, y=400.0, wd=72.27, ht=72.27, dp=0.0)
    # Act
    placed = parse_records(aux)
    # Assert
    assert placed == [{"file": "a.png", "page": 2, "bbox": [72.0, 400.0, 144.0, 472.0]}]


def test_repeated_record_keeps_the_original():
    # Arrange
    aux = _record("a.png", n=1, page=2) + _record("a.png", n=1, page=5)
    # Act
    placed = parse_records(aux)
    # Assert
    assert [p["page"] for p in placed] == [2]


def test_bar_record_gives_the_graphic_its_bar_x():
    # Arrange
    aux = _record("a.png", n=3) + f"\\v@figbar{{3}}{{{_sp(100.5)}}}\n"
    # Act
    placed = parse_records(aux)
    # Assert
    assert placed[0]["bar_x"] == 100.5


def test_graphic_without_a_bar_record_has_no_bar_x():
    # Arrange
    aux = _record("a.png", n=1) + f"\\v@figbar{{2}}{{{_sp(100.5)}}}\n"
    # Act
    placed = parse_records(aux)
    # Assert
    assert "bar_x" not in placed[0]


def test_empty_box_is_dropped():
    # Arrange
    aux = _record("a.png", wd=0.0)
    # Act
    placed = parse_records(aux)
    # Assert
    assert placed == []


# ---------------------------------------------------------------- identity


def test_figure_is_keyed_by_its_figrecipe_id(writer_figure):
    # Arrange
    root, ref = writer_figure
    # Act
    entry = describe_figure(ref, root)
    # Assert
    assert entry["id"] == FIGURE_ID


def test_figure_names_its_source_recipe_and_label(writer_figure):
    # Arrange
    root, ref = writer_figure
    media = "01_manuscript/contents/figures/caption_and_media"
    # Act
    entry = describe_figure(ref, root)
    # Assert
    assert (
        entry["source_image"],
        entry["recipe"],
        entry["label"],
        entry["clew_tracked"],
    ) == (
        f"{media}/01_accuracy.png",
        f"{media}/01_accuracy.yaml",
        "fig:01_accuracy",
        True,
    )


def test_figure_without_recipe_is_keyed_by_stem(tmp_path):
    # Arrange
    (tmp_path / "plain.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    # Act
    entry = describe_figure("plain.png", tmp_path)
    # Assert
    assert (entry["id"], entry["figrecipe"]) == ("plain", False)


def test_yaml_that_is_not_a_figrecipe_recipe_is_ignored(tmp_path):
    # Arrange
    (tmp_path / "plot.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (tmp_path / "plot.yaml").write_text("id: not_a_recipe\n", encoding="utf-8")
    # Act
    entry = describe_figure("plot", tmp_path)
    # Assert
    assert entry["id"] == "plot"


def test_symlinked_figure_finds_the_recipe_at_its_target(tmp_path):
    # Arrange
    out = tmp_path / "scripts" / "out"
    out.mkdir(parents=True)
    (out / "acc.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (out / "acc.yaml").write_text(RECIPE, encoding="utf-8")
    (tmp_path / "linked.png").symlink_to(out / "acc.png")
    # Act
    entry = describe_figure("linked.png", tmp_path)
    # Assert
    assert (entry["id"], entry["source_image"]) == (FIGURE_ID, "scripts/out/acc.png")


def test_figure_outside_a_nested_workspace_has_no_host_path(tmp_path):
    # Arrange
    out = tmp_path / "scripts" / "out"
    out.mkdir(parents=True)
    (out / "acc.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (out / "acc.yaml").write_text(RECIPE, encoding="utf-8")
    workspace = tmp_path / ".scitex" / "writer"
    workspace.mkdir(parents=True)
    (workspace / "fig.png").symlink_to(out / "acc.png")
    # Act
    entry = describe_figure("fig.png", workspace)
    # Assert
    assert (entry["source_image"], entry["recipe"]) == (
        "../../scripts/out/acc.png",
        "../../scripts/out/acc.yaml",
    )


def test_linked_figure_without_recipe_names_the_file_its_script_saved(tmp_path):
    # Arrange: a figure saved by a script (no recipe), linked into a nested
    # workspace's media dir, with the engine's converted copy beside it.
    out = tmp_path / "scripts" / "plot_out"
    out.mkdir(parents=True)
    (out / "01_example.jpg").write_bytes(b"\xff\xd8\xff saved by the run")
    workspace = tmp_path / ".scitex" / "writer"
    media = workspace / "01_manuscript" / "contents" / "figures" / "caption_and_media"
    (media / "jpg_for_compilation").mkdir(parents=True)
    (media / "01_example.jpg").symlink_to(out / "01_example.jpg")
    (media / "jpg_for_compilation" / "01_example.jpg").write_bytes(b"\xff\xd8\xff")
    ref = "01_manuscript/contents/figures/caption_and_media/jpg_for_compilation/01_example"
    # Act
    entry = describe_figure(ref, workspace)
    # Assert
    assert (entry["id"], entry["figrecipe"], entry["source_image"]) == (
        "01_example",
        False,
        "../../scripts/plot_out/01_example.jpg",
    )


def test_converted_copy_alone_names_no_source_image(tmp_path):
    # Arrange: only the engine's converted copy exists, nothing a run saved.
    media = tmp_path / "caption_and_media"
    (media / "jpg_for_compilation").mkdir(parents=True)
    (media / "jpg_for_compilation" / "02_copy.jpg").write_bytes(b"\xff\xd8\xff")
    # Act
    entry = describe_figure("caption_and_media/jpg_for_compilation/02_copy", tmp_path)
    # Assert
    assert "source_image" not in entry


def test_real_figrecipe_figure_is_keyed_by_the_id_figrecipe_recorded(tmp_path):
    # Arrange
    fr = pytest.importorskip("figrecipe")
    fig, ax = fr.subplots()
    ax.plot([1, 2, 3], [2, 1, 3])
    fr.save(fig, tmp_path / "accuracy.png", validate=False, verbose=False)
    yaml = pytest.importorskip("yaml")
    recorded = yaml.safe_load((tmp_path / "accuracy.yaml").read_text())["id"]
    # Act
    entry = describe_figure("accuracy.png", tmp_path)
    # Assert
    assert entry["id"] == recorded


# ---------------------------------------------------------------- the file


def test_build_figures_places_each_figure(writer_figure):
    # Arrange
    root, ref = writer_figure
    # Act
    figures = build_figures(_record(ref), root)
    # Assert
    assert (figures[FIGURE_ID]["page"], figures[FIGURE_ID]["bbox"]) == (
        2,
        [72.0, 400.0, 370.88, 599.25],
    )


def test_figure_anchor_is_added_under_the_figure_id():
    # Arrange
    figures = {FIGURE_ID: {"page": 2, "bbox": [1, 2, 3, 4], "image": "x.jpg"}}
    # Act
    anchors = add_figures({}, figures)
    # Assert
    assert anchors == {FIGURE_ID: {"page": 2, "bbox": [1, 2, 3, 4], "kind": "figure"}}


def test_figure_anchor_carries_the_bar_x():
    # Arrange
    figures = {FIGURE_ID: {"page": 2, "bbox": [1, 2, 3, 4], "bar_x": 0.5}}
    # Act
    anchors = add_figures({}, figures)
    # Assert
    assert anchors[FIGURE_ID]["bar_x"] == 0.5


def test_claim_anchor_of_the_same_id_is_kept():
    # Arrange
    claim = {"page": 1, "bbox": [5, 6, 7, 8]}
    # Act
    anchors = add_figures({"x": claim}, {"x": {"page": 2, "bbox": [1, 2, 3, 4]}})
    # Assert
    assert anchors["x"] == claim


def test_emit_writes_figures_and_their_anchors(writer_figure):
    # Arrange
    root, ref = writer_figure
    aux, pdf = root / "m.aux", root / "manuscript.pdf"
    aux.write_text(_record(ref), encoding="utf-8")
    pdf.write_bytes(b"%PDF-1.4\n")
    out = root / "manuscript.pdf-anchors.json"
    # Act
    emit(aux, pdf, out, root)
    # Assert
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert (
        payload["anchors"][FIGURE_ID]["bbox"] == payload["figures"][FIGURE_ID]["bbox"]
    )


# ---------------------------------------------------------------- injection


def test_recorder_goes_before_the_real_begin_document():
    # Arrange
    tex = "% \\begin{document} in a comment\n\\usepackage{graphicx}\n\\begin{document}\nx\n"
    # Act
    out = inject_recorder(tex)
    # Assert
    assert out.index(RECORDER_TEX) == tex.index("\\begin{document}\nx")


def test_recorder_is_injected_once():
    # Arrange
    tex = "\\begin{document}\nx\n"
    # Act
    out = inject_recorder(inject_recorder(tex))
    # Assert
    assert out.count(RECORDER_TEX) == 1


def test_recorder_is_not_counted_as_an_includegraphics(tmp_path):
    # Arrange
    from check_compile_artifacts import count_includegraphics

    tex = tmp_path / "compiled.tex"
    tex.write_text(inject_recorder("\\begin{document}\n\\includegraphics{a}\n"))
    # Act
    counted = count_includegraphics(tex)
    # Assert
    assert counted == 1
