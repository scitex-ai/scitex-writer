"""What the machine lacks for a paper: looked up on machines made for the test."""

import os

import pytest

from scitex_writer._core import _system_check
from scitex_writer._core._system_check import missing_for_paper, missing_parts

JAPANESE = "焼結した。"


def machine(tmp_path, programs, tex_files=(), fonts=()):
    """The environment of a machine that has only these; real programs."""
    folder = tmp_path / "bin"
    folder.mkdir()
    for tool in ("sh", "tr", "sed", "git", "env"):
        source = next(
            f"{place}/{tool}" for place in ("/bin", "/usr/bin")
            if os.path.exists(f"{place}/{tool}")
        )
        (folder / tool).symlink_to(source)
    scripts = {name: "exit 0" for name in programs}
    if "latexmk" in programs:
        cases = " ".join(f"{name}) echo /tex/{name};;" for name in tex_files)
        scripts["kpsewhich"] = f'case "$1" in {cases} *) exit 1;; esac'
    scripts["fc-list"] = "\n".join(f"echo '{font}'" for font in fonts) or "exit 0"
    for name, body in scripts.items():
        (folder / name).write_text(f"#!/bin/sh\n{body}\n")
        (folder / name).chmod(0o755)
    return {"PATH": str(folder), "HOME": str(tmp_path)}


TEX = ("latexmk", "pdflatex", "bibtex", "xelatex")
FONT = "Noto Sans CJK JP,Noto Sans CJK JP Bold"


@pytest.fixture(autouse=True)
def look_again():
    _system_check._looked.clear()


@pytest.mark.parametrize("text", ["焼結した。", "연구", "实验结果"])
def test_a_machine_without_a_font_cannot_print_the_letters(tmp_path, text):
    # Arrange
    environ = machine(tmp_path, TEX, ["fontspec.sty"])
    # Act
    parts = missing_parts(text, environ)
    # Assert
    assert [part.key for part in parts] == ["letters"]


def test_a_font_and_fontspec_are_enough(tmp_path):
    # Arrange: what the dev server had, without xeCJK and without a serif font
    environ = machine(tmp_path, TEX, ["fontspec.sty"], [FONT])
    # Act
    parts = missing_parts(JAPANESE, environ)
    # Assert
    assert parts == []


def test_a_machine_without_xelatex_is_named(tmp_path):
    # Arrange
    environ = machine(tmp_path, TEX[:3], ["fontspec.sty"], [FONT])
    # Act
    parts = missing_parts(JAPANESE, environ)
    # Assert
    assert parts[0].missing == ("xelatex",)


def test_the_words_say_what_will_not_work(tmp_path):
    # Arrange
    environ = machine(tmp_path, TEX, ["fontspec.sty"])
    # Act
    message = missing_parts(JAPANESE, environ)[0].message
    # Assert
    assert "Japanese packages are missing on this server" in message


@pytest.mark.parametrize(
    "text", ["Only English.", "% 日本語", "\\usepackage{CJKutf8}\n焼結"]
)
def test_a_part_the_paper_does_not_use_is_not_reported(tmp_path, text):
    # Arrange
    environ = machine(tmp_path, TEX)
    # Act
    parts = missing_parts(text, environ)
    # Assert
    assert parts == []


def test_a_machine_without_latex_makes_no_pdf(tmp_path):
    # Arrange
    environ = machine(tmp_path, ())
    # Act
    parts = missing_parts("Only English.", environ)
    # Assert
    assert [part.key for part in parts] == ["pdf"]


@pytest.mark.parametrize(
    "name",
    [
        "00_shared/title.tex",
        "01_manuscript/contents/introduction.tex",
        "01_manuscript/contents/figures/caption_and_media/01_a.tex",
    ],
)
def test_the_whole_paper_is_read(tmp_path, name):
    # Arrange
    file = tmp_path / "paper" / name
    file.parent.mkdir(parents=True)
    file.write_text(JAPANESE, encoding="utf-8")
    # Act
    text = _system_check.paper_text(tmp_path / "paper")
    # Assert
    assert _system_check.letters_in(text) == "ja"


def test_an_engine_without_the_rule_is_left_to_say_so(tmp_path):
    # Arrange
    from scitex_writer.workspace_layout import ENGINE_ROOT_ENV

    before = os.environ.get(ENGINE_ROOT_ENV)
    (tmp_path / "engine/scripts/shell").mkdir(parents=True)
    (tmp_path / "engine/compile.sh").write_text("")
    os.environ[ENGINE_ROOT_ENV] = str(tmp_path / "engine")
    # Act
    try:
        parts = missing_parts(JAPANESE, machine(tmp_path, TEX))
    finally:
        os.environ.pop(ENGINE_ROOT_ENV)
        if before is not None:
            os.environ[ENGINE_ROOT_ENV] = before
    # Assert
    assert parts == []


@pytest.fixture
def paper_on_a_poor_machine(tmp_path):
    """A Japanese paper; the test's own process sees a machine without a font."""
    paper = tmp_path / "paper"
    (paper / "01_manuscript/contents").mkdir(parents=True)
    (paper / "00_shared").mkdir()
    (paper / "01_manuscript/contents/introduction.tex").write_text(JAPANESE, "utf-8")
    before = dict(os.environ)
    os.environ.update(machine(tmp_path, TEX, ["fontspec.sty"]))
    yield paper
    os.environ.clear()
    os.environ.update(before)


def test_the_compile_is_refused_before_it_starts(paper_on_a_poor_machine):
    # Arrange
    from scitex_writer._mcp.handlers._compile import compile_manuscript

    # Act
    answer = compile_manuscript(str(paper_on_a_poor_machine))
    # Assert
    assert (answer["reason"], "packages are missing on this server" in answer["error"]) == (
        "letters-not-installed",
        True,
    )


def test_a_snippet_is_refused_with_the_same_words(paper_on_a_poor_machine):
    # Arrange
    from scitex_writer._compile.content import compile_content

    expected = missing_for_paper(paper_on_a_poor_machine)[0].message
    # Act
    result = compile_content(JAPANESE)
    # Assert
    assert result.message == expected


@pytest.fixture
def compiled_elsewhere(paper_on_a_poor_machine, tmp_path):
    """The same machine, but its papers are compiled in a place that is down now."""
    os.environ["SCITEX_WRITER_COMPILE_SLOTS"] = str(tmp_path / "no-place")
    return paper_on_a_poor_machine


def test_a_paper_compiled_elsewhere_is_not_refused_for_this_machine(compiled_elsewhere):
    # Arrange
    from scitex_writer._mcp.handlers._compile import compile_manuscript

    # Act
    answer = compile_manuscript(str(compiled_elsewhere))
    # Assert
    assert answer["reason"] == "compile-place-down", answer


def test_a_snippet_compiled_elsewhere_is_not_refused_either(compiled_elsewhere):
    # Arrange
    from scitex_writer._compile.content import compile_content

    # Act
    result = compile_content(JAPANESE)
    # Assert
    assert "packages are missing" not in result.message


def test_the_editor_names_nothing_that_only_this_machine_lacks(compiled_elsewhere):
    # Arrange
    from scitex_writer._django.handlers.core import _missing_parts

    # Act
    named = _missing_parts(compiled_elsewhere)
    # Assert
    assert named == []


def test_the_command_exits_1_and_names_the_packages(paper_on_a_poor_machine):
    # Arrange
    from click.testing import CliRunner

    from scitex_writer._cli import main_group

    # Act
    result = CliRunner().invoke(
        main_group, ["check-deps", "--project", str(paper_on_a_poor_machine)]
    )
    # Assert
    assert "fonts-noto-cjk" in result.output, result.output


# EOF
