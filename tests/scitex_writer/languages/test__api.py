"""``scitex_writer.languages``: the same words for a program as for an agent."""

from pathlib import Path

import pytest

import scitex_writer as sw

PATH = "01_manuscript/contents/introduction.tex"


@pytest.fixture
def paper(tmp_path):
    for name, text in {
        "config.yaml": "languages: {original: en, others: [ja], master: ai}\n",
        PATH: "Mice sleep.\n",
        f"languages/ja/{PATH}": "マウスは眠る。\n",
    }.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    yield str(tmp_path)


def test_a_text_that_was_carried_over_is_no_longer_listed(paper):
    # Arrange
    (one,) = sw.languages.list_changes(paper)["waiting"]
    versions = one["version"], one["original_version"]
    # Act
    sw.languages.mark_in_step(paper, one["language"], one["path"], *versions)
    # Assert
    assert sw.languages.list_changes(paper)["waiting"] == []


def test_a_host_finds_the_papers_with_something_waiting(paper):
    # Arrange
    folder = paper
    # Act
    found = sw.languages.list_waiting_papers(folder)
    # Assert
    assert found["papers"] == [{"project_dir": paper, "texts": 1}]


@pytest.mark.parametrize(
    "config, quiet_for",
    [
        ("languages: {original: en, others: [ja]}\n", 0),
        ("languages: {original: en, others: [ja], master: ai}\n", 60),
        ("languages: [\n", 0),
    ],
    ids=["a person edits the original", "somebody types just now", "broken"],
)
def test_a_host_starts_nothing_for_other_papers(paper, config, quiet_for):
    # Arrange
    (Path(paper) / "config.yaml").write_text(config)
    # Act
    found = sw.languages.list_waiting_papers(paper, quiet_for)
    # Assert
    assert found["papers"] == []
