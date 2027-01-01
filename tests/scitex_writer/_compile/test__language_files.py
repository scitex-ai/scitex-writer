"""A translation build reads and writes files of its own project only."""

import contextlib
import os

import pytest

from scitex_writer._compile._language import (
    UnknownLanguageError,
    compile_language,
    language_workspace,
)
from scitex_writer._utils._workspace_files import AccessError

from ._environment import environment

TEXTS = "01_manuscript/contents"
OTHER = "text of another project"


def _write(path, text=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _tree(folder):
    return {
        str(p.relative_to(folder)): os.readlink(p)
        if p.is_symlink()
        else p.read_bytes()
        if p.is_file()
        else None
        for p in sorted(folder.rglob("*"))
    }


@pytest.fixture(autouse=True)
def own_machine():
    """A person's own machine, also when another test has set Django up."""
    with environment(SCITEX_WRITER_CONFINE_LINKS="allow"):
        yield


@pytest.fixture(params=[".scitex/writer", "."])
def paper(tmp_path, request):
    work = tmp_path / "project" / request.param
    _write(
        work / "config.yaml",
        "languages: {original: en, others: [ja]}\npaper_version: '1.0'\n",
    )
    _write(work / TEXTS / "introduction.tex", "An apple.")
    _write(work / "languages/ja" / TEXTS / "introduction.tex", "りんご。")
    return work


@pytest.fixture
def other(tmp_path):
    """Another project on the same machine, with every name a build knows."""
    folder = tmp_path / "other"
    for name in (
        "config.yaml",
        "introduction.tex",
        "manuscript.pdf",
        "manuscript.aux",
        "manuscript.log",
        "compile_events.jsonl",
        "contents/introduction.tex",
        "logs/manuscript.log",
        "logs/manuscript.aux",
        "ja/config.yaml",
        "ja/01_manuscript/contents/introduction.tex",
    ):
        _write(folder / name, f"note: {OTHER}\n")
    return folder


@pytest.fixture
def refusing(own_machine):
    with environment(SCITEX_WRITER_CONFINE_LINKS="refuse"):
        yield


def _link(paper, name, target):
    """``name`` of the paper becomes a link; what was there goes."""
    path = paper / name
    if path.is_dir():
        path.rename(paper.parent / f"was-{path.name}")
    path.unlink(missing_ok=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(target)


def _compile(paper, during=lambda: None):
    """The real files the build saw, after a build that writes its results."""
    seen = {}

    def build(copy):
        home = next(p for p in copy.parents if p.name.startswith("scitex-writer-lang"))
        for path in home.rglob("*"):
            if path.is_file() and not path.is_symlink():
                seen[str(path)] = path.read_text(errors="replace")
        for name in ("manuscript.pdf", "logs/manuscript.log", "logs/manuscript.aux"):
            _write(copy / "01_manuscript" / name, "made")
        during()
        return {"success": True}

    with contextlib.suppress(AccessError, UnknownLanguageError):
        compile_language(paper, "manuscript", "ja", build)
    return seen


#: A name of the paper that is a link, and what it shows of the other project.
LINKS = {
    "languages": ".",
    "languages/ja": ".",
    "languages/ja/config.yaml": "config.yaml",
    "languages/ja/01_manuscript": ".",
    "languages/ja/01_manuscript/contents": "contents",
    "languages/ja/01_manuscript/contents/introduction.tex": "introduction.tex",
    "config.yaml": "config.yaml",
    "00_shared": ".",
    "logs": "logs",
    "01_manuscript": ".",
    "01_manuscript/contents": "contents",
    "01_manuscript/logs": "logs",
    "01_manuscript/logs/manuscript.log": "manuscript.log",
    "01_manuscript/logs/manuscript.aux": "manuscript.aux",
    "01_manuscript/manuscript.aux": "manuscript.aux",
    "01_manuscript/manuscript.ja.aux": "manuscript.aux",
    "01_manuscript/manuscript.ja.pdf": "manuscript.pdf",
    "01_manuscript/manuscript.pdf": "manuscript.pdf",
    "01_manuscript/manuscript.pdf-notes.json": "config.yaml",
}


@pytest.mark.parametrize("name", LINKS)
def test_text_of_another_project_gets_into_no_real_file(paper, other, refusing, name):
    # Arrange
    _link(paper, name, other / LINKS[name])
    # Act
    seen = _compile(paper)
    # Assert
    kept = {k: v for k, v in _tree(paper).items() if isinstance(v, bytes)}
    assert [k for k, v in seen.items() if OTHER in v] + [
        k for k, v in kept.items() if OTHER.encode() in v
    ] == []


@pytest.mark.parametrize("name", LINKS)
def test_another_project_stays_as_it_is(paper, other, refusing, name):
    # Arrange
    _link(paper, name, other / LINKS[name])
    before = _tree(other)
    # Act
    _compile(paper)
    # Assert
    assert _tree(other) == before


@pytest.mark.parametrize("name", LINKS)
def test_names_in_another_project_are_not_shown(paper, other, refusing, tmp_path, name):
    # Arrange
    _link(paper, name, other / LINKS[name])
    into = tmp_path / "into"
    into.mkdir()
    # Act
    with contextlib.suppress(AccessError, UnknownLanguageError):
        language_workspace(paper, "ja", into)
    shown = {os.readlink(p) for p in into.rglob("*") if p.is_symlink()}
    # Assert: at most the paper's own link is there, never one made for a name found
    own = os.path.normpath(other / LINKS[name])
    assert {t for t in shown if t.startswith(str(other))} <= {own}


@pytest.mark.parametrize("name", ["01_manuscript", "01_manuscript/logs", "logs"])
def test_folder_that_becomes_a_link_during_the_build(paper, other, refusing, name):
    # Arrange
    before = _tree(other)
    # Act
    _compile(paper, during=lambda: _link(paper, name, other))
    # Assert
    assert _tree(other) == before


@pytest.mark.parametrize("name", ["01_manuscript/logs", "01_manuscript/manuscript.aux"])
def test_own_machine_what_a_link_shows_keeps_its_content(paper, other, name):
    # Arrange
    _link(paper, name, other / LINKS[name])
    before = _tree(other)
    # Act
    _compile(paper)
    after = _tree(other)
    # Assert: the translation's own log may be new there, as the person linked it
    assert {k: after.get(k) for k in before} == before


def test_a_linked_folder_is_no_language_of_the_paper(paper, tmp_path):
    # Arrange
    elsewhere = tmp_path / "translations"
    (paper / "languages/ja").rename(elsewhere)
    (paper / "languages/ja").symlink_to(elsewhere)
    # Act
    seen = _compile(paper)
    # Assert
    assert seen == {}


def test_a_text_with_only_comments_leaves_the_original(paper):
    # Arrange
    _write(paper / "languages/ja" / TEXTS / "introduction.tex", "% later\n")
    # Act
    seen = _compile(paper)
    # Assert
    assert ("An apple." in seen.values(), "% later\n" in seen.values()) == (True, False)


# EOF
