"""Which languages a paper has, and where their texts are."""

import pytest

from scitex_sdk.file_versions import file_version
from scitex_writer._utils._paper_languages import (
    has_text,
    in_language,
    paper_languages,
    without_language,
)
from scitex_writer._utils._workspace_files import AccessError, WorkspaceFiles


@pytest.mark.parametrize(
    "config, expected",
    [
        ("languages: {original: en, others: [ja]}", ("en", ["ja"])),
        ("languages: {original: ja, others: [en, pt-BR]}", ("ja", ["en", "pt-BR"])),
        ("languages: {others: ja}", ("en", ["ja"])),
        ("languages: {original: en, others: [ja, en, ja]}", ("en", ["ja"])),
        ("languages: {others: ['../ja', no, 7, ja/x, '']}", ("en", [])),
        ("languages: {others: [ja], master: ai}", ("en", ["en-x-author", "ja"])),
        ("languages: {original: ja, master: ai}", ("ja", ["ja-x-author"])),
        ("languages: {others: [ja-x-author]}", ("en", ["ja-x-author"])),
        ("languages: {others: [ja-x-me]}", ("en", [])),
        ("languages: [ja]", ("en", [])),
        ("other: 1", ("en", [])),
        ("languages: {", ("en", [])),
    ],
)
def test_the_config_names_the_languages(tmp_path, config, expected):
    # Arrange
    (tmp_path / "config.yaml").write_text(config)
    # Act
    found = paper_languages(WorkspaceFiles(tmp_path))
    # Assert
    assert found == expected


def test_a_paper_without_a_config_has_one_language(tmp_path):
    # Arrange
    files = WorkspaceFiles(tmp_path)
    # Act
    found = paper_languages(files)
    # Assert
    assert found == ("en", [])


def test_a_folder_of_texts_is_a_language_too(tmp_path):
    # Arrange
    for name in ("ja", ".git", "archive-old", "pt-BR"):
        (tmp_path / "languages" / name).mkdir(parents=True)
    (tmp_path / "languages/fr").write_text("a file")
    # Act
    found = paper_languages(WorkspaceFiles(tmp_path))
    # Assert
    assert found == ("en", ["ja", "pt-BR"])


@pytest.mark.parametrize("config", ["", "languages: {others: [ja]}"])
def test_a_link_is_no_language(tmp_path, config):
    # Arrange
    (tmp_path / "config.yaml").write_text(config)
    (tmp_path / "languages").mkdir()
    (tmp_path / "languages/ja").symlink_to("..")
    # Act
    found = paper_languages(WorkspaceFiles(tmp_path))
    # Assert
    assert found == ("en", [])


@pytest.mark.parametrize(
    "text, expected",
    [
        ("", False),
        ("\n  \n", False),
        ("% a\n\n  % b\n", False),
        ("% a\n川\n", True),
        ("5 \\% \n", True),
    ],
)
def test_comments_alone_are_no_text(text, expected):
    # Arrange
    # Act
    found = has_text(text)
    # Assert
    assert found is expected


def test_a_text_has_its_place_in_another_language():
    # Arrange
    path = "01_manuscript/contents/introduction.tex"
    # Act
    place = in_language(path, "ja")
    # Assert
    assert place == "languages/ja/01_manuscript/contents/introduction.tex"


@pytest.mark.parametrize(
    "path, expected",
    [
        ("languages/ja/00_shared/title.tex", ("00_shared/title.tex", "ja")),
        ("00_shared/title.tex", ("00_shared/title.tex", None)),
        ("languages/../00_shared/a.tex", ("languages/../00_shared/a.tex", None)),
    ],
)
def test_the_original_of_a_text_is_found(path, expected):
    # Arrange
    # Act
    found = without_language(path)
    # Assert
    assert found == expected


@pytest.mark.parametrize("linked", ["languages", "languages/ja", "languages/ja/a.tex"])
def test_a_text_is_not_written_through_a_link(tmp_path, linked):
    # Arrange
    (tmp_path / "a.tex").write_text("original")
    (tmp_path / "ja").symlink_to(".")
    place = tmp_path / linked
    place.parent.mkdir(parents=True, exist_ok=True)
    place.symlink_to(tmp_path / ("a.tex" if linked.endswith(".tex") else "."))
    files = WorkspaceFiles(tmp_path)
    version = file_version(b"original")
    # Act
    try:
        files.save("languages/ja/a.tex", b"new", expected=version, unlinked=True)
        refused = False
    except AccessError:
        refused = True
    # Assert
    assert (refused, (tmp_path / "a.tex").read_text()) == (True, "original")


# EOF
