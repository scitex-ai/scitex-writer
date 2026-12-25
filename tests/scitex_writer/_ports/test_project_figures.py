"""Project figures: images made outside the writer workspace reach the manuscript."""

from __future__ import annotations

import os

import pytest
from PIL import Image

from scitex_writer._ports.project_figures import (
    SOURCE_MARKER,
    ProjectFigureError,
    add_project_figure,
    list_project_figures,
    project_root_of,
)


def _png(path, color="navy"):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 8), color).save(path)
    return path


@pytest.fixture
def project(tmp_path):
    """A hub-shaped project: workspace under .scitex/writer, figures outside."""
    root = tmp_path / "first-study"
    ws = root / ".scitex" / "writer"
    media = ws / "01_manuscript/contents/figures/caption_and_media"
    media.mkdir(parents=True)
    (ws / "00_shared").mkdir()
    (media / "01_example_figure.tex").write_text("\\label{fig:01_example_figure}\n")
    (media / "02_another_example.tex").write_text("\\label{fig:02_another_example}\n")
    # FigRecipe output at the project root, with its recipe.
    _png(root / "new_figure_001.png")
    (root / "new_figure_001.yaml").write_text("figrecipe: 1\n")
    # A template figure and a session output.
    _png(root / "figures/sample_plot.png")
    _png(root / "scripts/plot_out/fig.jpeg")
    # Never project figures: hidden dirs, the workspace's own media, non-images.
    _png(root / ".git/objects/x.png")
    _png(media / "01_example_figure.png")
    (root / "paper.pdf").write_bytes(b"%PDF-1.4")
    return root, ws, media


def test_project_root_of_strips_the_writer_workspace_segment(tmp_path):
    # Arrange
    workspace = tmp_path / "p/.scitex/writer"
    # Act
    root = project_root_of(workspace)
    # Assert
    assert root == tmp_path / "p"


def test_project_root_of_a_standalone_workspace_is_itself(tmp_path):
    # Arrange
    workspace = tmp_path / "standalone"
    # Act
    root = project_root_of(workspace)
    # Assert
    assert root == workspace


def test_lists_project_images_outside_hidden_dirs_and_workspace(project):
    # Arrange
    _, ws, _ = project
    # Act
    rows = list_project_figures(ws)
    # Assert
    assert {row["path"]: (row["recipe"], row["label"]) for row in rows} == {
        "new_figure_001.png": ("new_figure_001.yaml", None),
        "figures/sample_plot.png": (None, None),
        "scripts/plot_out/fig.jpeg": (None, None),
    }


def test_newest_figure_is_listed_first(project):
    # Arrange
    root, ws, _ = project
    os.utime(root / "figures/sample_plot.png", (1, 1))
    os.utime(root / "scripts/plot_out/fig.jpeg", (2, 2))
    os.utime(root / "new_figure_001.png", (3, 3))
    # Act
    rows = list_project_figures(ws)
    # Assert
    assert [row["path"] for row in rows] == [
        "new_figure_001.png",
        "scripts/plot_out/fig.jpeg",
        "figures/sample_plot.png",
    ]


def test_add_returns_next_figure_number_and_reference(project):
    # Arrange
    _, ws, _ = project
    # Act
    result = add_project_figure(ws, "new_figure_001.png")
    # Assert
    assert (result["name"], result["insert"], result["refreshed"]) == (
        "03_new_figure_001",
        "Figure~\\ref{fig:03_new_figure_001}",
        False,
    )


def test_add_copies_the_image_into_caption_and_media(project):
    # Arrange
    root, ws, media = project
    # Act
    add_project_figure(ws, "new_figure_001.png")
    # Assert
    assert (media / "03_new_figure_001.png").read_bytes() == (
        root / "new_figure_001.png"
    ).read_bytes()


def test_add_writes_a_caption_recording_source_recipe_and_label(project):
    # Arrange
    _, ws, media = project
    # Act
    add_project_figure(ws, "new_figure_001.png")
    caption = (media / "03_new_figure_001.tex").read_text()
    # Assert
    assert [
        f"{SOURCE_MARKER} new_figure_001.png" in caption,
        "\\caption{" in caption,
        "\\label{fig:03_new_figure_001}" in caption,
        "new\\_figure\\_001.yaml" in caption,
    ] == [True, True, True, True]


def test_add_keeps_the_caption_the_author_wrote(project):
    # Arrange
    _, ws, media = project
    # Act
    add_project_figure(ws, "new_figure_001.png", caption="Growth of 5% in sun.")
    # Assert
    assert "\\caption{Growth of 5\\% in sun.}" in (
        media / "03_new_figure_001.tex"
    ).read_text()


def test_listing_marks_an_added_figure_with_its_label(project):
    # Arrange
    _, ws, _ = project
    add_project_figure(ws, "new_figure_001.png")
    # Act
    rows = list_project_figures(ws)
    # Assert
    assert {row["path"]: row["label"] for row in rows}["new_figure_001.png"] == (
        "fig:03_new_figure_001"
    )


@pytest.fixture
def refreshed(project):
    """The same source added twice, re-made in between, with stale derived JPGs."""
    root, ws, media = project
    add_project_figure(ws, "new_figure_001.png")
    (media / "03_new_figure_001.jpg").write_bytes(b"stale")
    (media / "jpg_for_compilation").mkdir()
    (media / "jpg_for_compilation/03_new_figure_001.jpg").write_bytes(b"stale")
    _png(root / "new_figure_001.png", color="red")
    result = add_project_figure(ws, "new_figure_001.png")
    return root, media, result


def test_adding_same_source_again_keeps_its_name(refreshed):
    # Arrange
    _, _, result = refreshed
    # Act
    observed = (result["name"], result["refreshed"])
    # Assert
    assert observed == ("03_new_figure_001", True)


def test_adding_same_source_again_creates_no_duplicate_caption(refreshed):
    # Arrange
    _, media, _ = refreshed
    # Act
    captions = sorted(p.name for p in media.glob("0*.tex"))
    # Assert
    assert captions == [
        "01_example_figure.tex",
        "02_another_example.tex",
        "03_new_figure_001.tex",
    ]


def test_refresh_drops_stale_derived_jpgs_and_copies_the_new_image(refreshed):
    # Arrange
    root, media, _ = refreshed
    # Act
    state = (
        (media / "03_new_figure_001.jpg").exists(),
        (media / "jpg_for_compilation/03_new_figure_001.jpg").exists(),
        (media / "03_new_figure_001.png").read_bytes()
        == (root / "new_figure_001.png").read_bytes(),
    )
    # Assert
    assert state == (False, False, True)


def test_jpeg_is_stored_with_the_extension_the_engine_globs(project):
    # Arrange
    _, ws, media = project
    # Act
    add_project_figure(ws, "scripts/plot_out/fig.jpeg")
    # Assert
    assert (media / "03_fig.jpg").is_file()


@pytest.mark.parametrize(
    "source",
    [
        "../outside.png",
        "/etc/passwd",
        ".git/objects/x.png",
        "paper.pdf",
        "missing.png",
        ".scitex/writer/01_manuscript/contents/figures/caption_and_media/01_example_figure.png",
    ],
)
def test_rejects_sources_outside_hidden_unsupported_or_missing(project, source):
    # Arrange
    root, ws, _ = project
    _png(root.parent / "outside.png")
    # Act
    call = lambda: add_project_figure(ws, source)  # noqa: E731
    # Assert
    with pytest.raises(ProjectFigureError):
        call()


@pytest.fixture
def symlinked(project, tmp_path):
    root, ws, _ = project
    (root / "link.png").symlink_to(_png(tmp_path / "secret.png"))
    return ws


def test_symlink_escaping_project_is_not_listed(symlinked):
    # Arrange
    ws = symlinked
    # Act
    paths = {row["path"] for row in list_project_figures(ws)}
    # Assert
    assert "link.png" not in paths


def test_symlink_escaping_project_is_refused(symlinked):
    # Arrange
    ws = symlinked
    # Act
    call = lambda: add_project_figure(ws, "link.png")  # noqa: E731
    # Assert
    with pytest.raises(ProjectFigureError):
        call()


@pytest.fixture
def standalone(tmp_path):
    ws = tmp_path / "paper"
    media = ws / "01_manuscript/contents/figures/caption_and_media"
    media.mkdir(parents=True)
    (ws / "00_shared").mkdir()
    _png(media / "01_x.png")
    _png(ws / "plots/result.png")
    return ws


def test_standalone_workspace_lists_only_images_outside_its_documents(standalone):
    # Arrange
    ws = standalone
    # Act
    paths = [row["path"] for row in list_project_figures(ws)]
    # Assert
    assert paths == ["plots/result.png"]


def test_standalone_workspace_adds_after_its_existing_figures(standalone):
    # Arrange
    ws = standalone
    # Act
    result = add_project_figure(ws, "plots/result.png")
    # Assert
    assert result["name"] == "02_result"


def test_added_image_is_a_relative_link_to_the_project_file(project):
    # Arrange
    root, ws, media = project
    # Act
    add_project_figure(ws, "new_figure_001.png")
    link = media / "03_new_figure_001.png"
    # Assert
    assert (
        link.is_symlink(),
        os.path.isabs(os.readlink(link)),
        link.resolve() == (root / "new_figure_001.png").resolve(),
    ) == (True, False, True)
