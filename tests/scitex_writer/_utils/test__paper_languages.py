"""Which languages a paper has, and where their texts are."""

import pytest

from scitex_writer._utils._paper_languages import (
    in_language,
    paper_languages,
    without_language,
)
from scitex_writer._utils._workspace_files import WorkspaceFiles


@pytest.mark.parametrize(
    "config, expected",
    [
        ("languages: {original: en, others: [ja]}", ("en", ["ja"])),
        ("languages: {original: ja, others: [en, pt-BR]}", ("ja", ["en", "pt-BR"])),
        ("languages: {others: ja}", ("en", ["ja"])),
        ("languages: {original: en, others: [ja, en, ja]}", ("en", ["ja"])),
        ("languages: {others: ['../ja', no, 7, ja/x, '']}", ("en", [])),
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


# EOF
