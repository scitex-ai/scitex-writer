"""Building a translation: a copy of the paper with languages/<code>/ laid over it."""

import contextlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scitex_writer._compile._event_log import read_events, record_event
from scitex_writer._compile._language import (
    CODE,
    UnknownLanguageError,
    compile_language,
    is_translation,
    language_workspace,
    surround,
)

from ._environment import environment

TEXTS = "01_manuscript/contents"


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _files(folder):
    """Every path below ``folder`` with its content or link target."""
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


@pytest.fixture
def paper(tmp_path):
    """A made-up paper with one translated and one untranslated text."""
    root = tmp_path / "project"
    work = root / ".scitex/writer"
    _write(work / "config.yaml", "languages: {original: en, others: [ja, de]}\n")
    _write(work / "00_shared/title.tex", "A title")
    _write(work / TEXTS / "introduction.tex", "An apple.")
    _write(work / TEXTS / "methods.tex", "A pear.")
    _write(work / "02_supplementary/contents/methods.tex", "More pears.")
    _write(work / "01_manuscript/manuscript.pdf", "the original's PDF")
    _write(work / "01_manuscript/logs/manuscript.log", "the original's log")
    _write(work / "languages/ja" / TEXTS / "introduction.tex", "りんご。")
    _write(work / "languages/ja/.pairs.json", "{}")
    return work


@pytest.fixture
def into(tmp_path):
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    return folder


def _build_pdf(copy):
    """A build without LaTeX: the "PDF" holds the text it was made from."""
    text = (copy / TEXTS / "introduction.tex").read_text(encoding="utf-8")
    pdf = _write(copy / "01_manuscript/manuscript.pdf", text)
    _write(copy / "01_manuscript/manuscript.pdf-anchors.json", "[]")
    log = _write(copy / "01_manuscript/logs/manuscript.log", "made")
    _write(copy / "01_manuscript/logs/manuscript.aux", "numbers")
    return {
        "success": True,
        "output_pdf": str(pdf),
        "diagnostics": {"log_path": str(log), "seen": [f"{copy}/00_shared/title.tex"]},
    }


def _build_fails(copy):
    log = _write(copy / "01_manuscript/logs/manuscript.log", "it broke")
    return {"success": False, "log_path": str(log)}


def test_translated_text_replaces_the_original_one(paper, into):
    # Arrange
    text = f"{TEXTS}/introduction.tex"
    # Act
    copy = language_workspace(paper, "ja", into)
    # Assert
    assert (copy / text).read_text(encoding="utf-8") == "りんご。"


def test_text_without_a_translation_is_the_original_one(paper, into):
    # Arrange
    text = f"{TEXTS}/methods.tex"
    # Act
    copy = language_workspace(paper, "ja", into)
    # Assert
    assert (copy / text).read_text(encoding="utf-8") == "A pear."


def test_copy_has_neither_translations_nor_the_original_pdf(paper, into):
    # Arrange
    unwanted = ["languages", "01_manuscript/manuscript.pdf", "01_manuscript/logs/x"]
    _write(paper / "logs/global.log", "old")
    # Act
    copy = language_workspace(paper, "ja", into)
    # Assert
    assert [u for u in [*unwanted, "logs"] if (copy / u).exists()] == []


def test_link_out_of_the_paper_still_opens_the_figure(paper, into):
    # Arrange
    figure = _write(paper.parents[1] / "scripts/plot_out/apples.png", "figure")
    link = paper / "01_manuscript/contents/figures/apples.png"
    link.parent.mkdir()
    link.symlink_to(os.path.relpath(figure, link.parent))
    # Act
    copy = language_workspace(paper, "ja", into)
    # Assert
    assert (copy / link.relative_to(paper)).read_text() == "figure"


def test_figure_check_judges_the_copy_like_the_paper(paper, into):
    # Arrange
    script = Path(__file__).parents[3] / "scripts/python/check_media_provenance.py"
    figure = _write(paper.parents[1] / "scripts/plot_out/apples.png", "figure")
    link = paper / "01_manuscript/contents/figures/caption_and_media/01_apples.png"
    link.parent.mkdir(parents=True)
    link.symlink_to(os.path.relpath(figure, link.parent))
    args = [sys.executable, str(script), "--require-under-scripts", "--level", "error"]
    # Act
    copy = language_workspace(paper, "ja", into)
    surround(copy, paper)
    codes = [subprocess.run([*args, str(w)]).returncode for w in (paper, copy)]
    # Assert
    assert codes == [0, 0]


def test_copy_shows_the_project_but_not_its_history(paper, into):
    # Arrange
    _write(paper.parents[1] / ".git/config", "")
    _write(paper.parents[1] / "scripts/plot.py", "")
    # Act
    copy = language_workspace(paper, "ja", into)
    surround(copy, paper)
    # Assert
    assert sorted(p.name for p in copy.parents[1].iterdir()) == [".scitex", "scripts"]


def test_prepared_copy_has_no_link_that_leads_out(paper, into):
    # Arrange
    _write(paper.parents[1] / "scripts/plot.py", "")
    (paper / "00_shared/first.tex").symlink_to(paper / TEXTS / "introduction.tex")
    # Act
    copy = language_workspace(paper, "ja", into)
    links = [p for p in into.rglob("*") if p.is_symlink()]
    # Assert
    assert [p.resolve().is_relative_to(copy.resolve()) for p in links] == [True]


@pytest.mark.parametrize("absolute", [True, False])
def test_link_inside_the_paper_opens_the_translated_file(paper, into, absolute):
    # Arrange
    target = paper / TEXTS / "introduction.tex"
    link = paper / "00_shared/first.tex"
    link.symlink_to(target if absolute else os.path.relpath(target, link.parent))
    # Act
    copy = language_workspace(paper, "ja", into)
    # Assert
    assert (copy / "00_shared/first.tex").read_text(encoding="utf-8") == "りんご。"


def test_translation_over_a_linked_file_leaves_the_persons_file(paper, into):
    # Arrange
    outside = _write(paper.parents[1] / "notes/discussion.tex", "A plum.")
    (paper / TEXTS / "discussion.tex").symlink_to(outside)
    _write(paper / "languages/ja" / TEXTS / "discussion.tex", "すもも。")
    # Act
    copy = language_workspace(paper, "ja", into)
    # Assert
    assert (
        outside.read_text(),
        (copy / TEXTS / "discussion.tex").read_text(encoding="utf-8"),
    ) == ("A plum.", "すもも。")


def test_translation_into_a_linked_folder_leaves_the_persons_folder(paper, into):
    # Arrange
    outside = paper.parents[1] / "captions"
    _write(outside / "01.tex", "Apples.")
    _write(outside / "02.tex", "Pears.")
    before = _files(outside)
    (paper / TEXTS / "captions").symlink_to(outside)
    _write(paper / "languages/ja" / TEXTS / "captions/01.tex", "りんご。")
    # Act
    copy = language_workspace(paper, "ja", into)
    # Assert
    shown = [
        (copy / TEXTS / "captions" / n).read_text("utf-8") for n in ("01.tex", "02.tex")
    ]
    assert (_files(outside), shown) == (before, ["りんご。", "Pears."])


@pytest.mark.parametrize("name", ["fr", "../ja", "JA", "", False, 7])
def test_unknown_language_is_refused(paper, name):
    # Arrange
    check = is_translation
    # Act
    # Assert
    with pytest.raises(UnknownLanguageError):
        check(paper, name)


def _kept_by_agents(paper):
    _write(paper / "config.yaml", "languages: {original: en, master: ai}\n")


def test_the_author_s_version_nobody_began_is_the_original(paper, into):
    # Arrange
    _kept_by_agents(paper)
    # Act
    copy = language_workspace(paper, "en-x-author", into)
    # Assert
    assert (copy / TEXTS / "introduction.tex").read_text() == "An apple."


def test_the_author_s_version_is_built_with_the_author_s_words(paper, into):
    # Arrange
    _kept_by_agents(paper)
    _write(paper / "languages/en-x-author" / TEXTS / "introduction.tex", "My apple.")
    # Act
    copy = language_workspace(paper, "en-x-author", into)
    # Assert
    assert (copy / TEXTS / "introduction.tex").read_text() == "My apple."


def test_named_language_without_a_folder_is_refused(paper):
    # Arrange
    check = is_translation
    # Act
    # Assert
    with pytest.raises(UnknownLanguageError, match="languages/de/"):
        check(paper, "de")


@pytest.mark.parametrize("name", [None, "en"])
def test_original_is_no_translation(paper, name):
    # Arrange
    check = is_translation
    # Act
    answer = check(paper, name)
    # Assert
    assert answer is False


def test_same_codes_as_the_language_check():
    # Arrange
    script = Path(__file__).parents[3] / "scripts/python/check_languages.py"
    # Act
    text = script.read_text(encoding="utf-8")
    # Assert
    assert CODE.pattern in text


def test_pdf_is_kept_beside_the_original_one(paper):
    # Arrange
    folder = paper / "01_manuscript"
    # Act
    result = compile_language(paper, "manuscript", "ja", _build_pdf)
    # Assert
    assert (
        result["output_pdf"],
        (folder / "manuscript.ja.pdf").read_text(encoding="utf-8"),
        (folder / "manuscript.pdf").read_text(encoding="utf-8"),
    ) == (str(folder / "manuscript.ja.pdf"), "りんご。", "the original's PDF")


def test_only_new_files_named_by_the_language_appear(paper):
    # Arrange
    before = _files(paper)
    # Act
    compile_language(paper, "manuscript", "ja", _build_pdf)
    after = _files(paper)
    # Assert
    assert ({k: after.get(k) for k in before}, sorted(set(after) - set(before))) == (
        before,
        [
            "01_manuscript/logs/manuscript.ja.log",
            "01_manuscript/manuscript.ja.aux",
            "01_manuscript/manuscript.ja.pdf",
            "01_manuscript/manuscript.ja.pdf-anchors.json",
            "01_manuscript/manuscript.ja.pdf-translation.json",
        ],
    )


def test_answer_names_no_path_of_the_temporary_copy(paper):
    # Arrange
    seen = []

    def build(copy):
        seen.append(str(copy))
        return _build_pdf(copy)

    # Act
    result = compile_language(paper, "manuscript", "ja", build)
    # Assert
    assert (seen[0] in json.dumps(result), result["diagnostics"]) == (
        False,
        {
            "log_path": str(paper / "01_manuscript/logs/manuscript.ja.log"),
            "seen": [str(paper / "00_shared/title.tex")],
        },
    )


def _build_names(*said):
    """A build that failed and says so, as the messages of a compile do."""

    def build(copy):
        lines = [line.format(copy=copy) for line in said]
        return {"success": False, "diagnostics": {"items": lines}}

    return build


@pytest.mark.parametrize(
    ("said", "expected"),
    [
        (f"{TEXTS}/introduction.tex", f"languages/ja/{TEXTS}/introduction.tex"),
        (f"no such command at {TEXTS}/introduction.tex:3", None),
        (f"(./{TEXTS}/introduction.tex", f"(./languages/ja/{TEXTS}/introduction.tex"),
        (f"{TEXTS}/methods.tex:2", f"{TEXTS}/methods.tex:2"),
        (f"my/{TEXTS}/introduction.tex", f"my/{TEXTS}/introduction.tex"),
        (f"{TEXTS}/introduction.tex.bak", f"{TEXTS}/introduction.tex.bak"),
    ],
)
def test_message_names_the_text_that_was_printed(paper, said, expected):
    # Arrange
    expected = expected or f"no such command at languages/ja/{TEXTS}/introduction.tex:3"
    # Act
    result = compile_language(paper, "manuscript", "ja", _build_names(said))
    # Assert
    assert result["diagnostics"]["items"] == [expected]


def test_whole_path_in_a_message_leads_to_the_translated_text(paper):
    # Arrange
    build = _build_names(f"{{copy}}/{TEXTS}/introduction.tex:3")
    # Act
    result = compile_language(paper, "manuscript", "ja", build)
    # Assert
    assert result["diagnostics"]["items"] == [
        f"{paper}/languages/ja/{TEXTS}/introduction.tex:3"
    ]


def test_message_about_a_text_with_only_comments_names_the_original(paper):
    # Arrange
    _write(paper / "languages/ja" / TEXTS / "methods.tex", "% not translated yet\n")
    # Act
    result = compile_language(
        paper, "manuscript", "ja", _build_names(f"{TEXTS}/methods.tex:1")
    )
    # Assert
    assert result["diagnostics"]["items"] == [f"{TEXTS}/methods.tex:1"]


def test_failed_build_keeps_its_log_and_the_last_pdf(paper):
    # Arrange
    compile_language(paper, "manuscript", "ja", _build_pdf)
    # Act
    result = compile_language(paper, "manuscript", "ja", _build_fails)
    # Assert
    assert (
        Path(result["log_path"]).read_text(),
        (paper / "01_manuscript/manuscript.ja.pdf").read_text(encoding="utf-8"),
    ) == ("it broke", "りんご。")


def test_main_text_reads_the_numbers_of_the_translated_supplement(paper, into):
    # Arrange
    _write(paper / "02_supplementary/supplementary.aux", "original")
    _write(paper / "02_supplementary/supplementary.ja.aux", "translation")
    # Act
    copy = language_workspace(paper, "ja", into)
    # Assert
    assert (copy / "02_supplementary/supplementary.aux").read_text() == "translation"


def test_temporary_copy_is_gone_after_a_build_that_raises(paper):
    # Arrange
    seen = []

    def build(copy):
        seen.append(copy)
        raise RuntimeError("stop")

    # Act
    with contextlib.suppress(RuntimeError):
        compile_language(paper, "manuscript", "ja", build)
    # Assert
    assert not seen[0].exists()


def _git(folder, *words):
    name = ["-c", "user.name=a", "-c", "user.email=a@example.invalid"]
    subprocess.run(["git", "-C", str(folder), *name, *words], check=True)


@pytest.mark.parametrize(
    "config, version",
    [
        ("", "v0.8"),
        ("paper_version: true\n", "v0.8"),
        ("paper_version: 2.1\n", "v2.1"),
        ("paper_version: false\n", None),
    ],
)
def test_translation_carries_the_version_of_the_paper(paper, config, version):
    # Arrange
    from scitex_writer._mcp.handlers._paper_version import resolve_paper_version

    _write(paper / "config.yaml", (paper / "config.yaml").read_text() + config)
    project = paper.parents[1]
    _git(project, "init", "-q")
    _git(project, "add", ".")
    _git(project, "commit", "-qm", "x")
    _git(project, "tag", "v0.8")
    seen = []

    def build(copy):
        seen.append(resolve_paper_version(copy, environ={}))
        return {"success": False}

    # Act
    compile_language(paper, "manuscript", "ja", build)
    # Assert
    assert seen == [version]


def test_event_log_of_the_paper_tells_of_the_translation(paper):
    # Arrange
    def build(copy):
        result = _build_pdf(copy)
        pdf = result["output_pdf"]
        record_event(
            copy, "success", doc_type="manuscript", entry_point="mcp", output_pdf=pdf
        )
        return result

    # Act
    compile_language(paper, "manuscript", "ja", build)
    event = read_events(paper)[-1]
    # Assert
    assert (event["language"], event["workspace"], event["output_pdf"]) == (
        "ja",
        str(paper),
        str(paper / "01_manuscript/manuscript.ja.pdf"),
    )


def test_event_of_a_build_that_raises_is_kept(paper):
    # Arrange
    def build(copy):
        record_event(copy, "attempt", doc_type="manuscript", entry_point="mcp")
        raise RuntimeError("stop")

    # Act
    with contextlib.suppress(RuntimeError):
        compile_language(paper, "manuscript", "ja", build)
    # Assert
    assert [event["kind"] for event in read_events(paper)] == ["attempt"]


def test_error_of_the_build_reaches_the_caller(paper):
    # Arrange
    def build(copy):
        raise RuntimeError("stop")

    # Act
    # Assert
    with pytest.raises(RuntimeError, match="stop"):
        compile_language(paper, "manuscript", "ja", build)


def test_the_refusal_names_no_folder_of_the_server(paper):
    # Arrange
    said = ""
    # Act
    try:
        is_translation(paper, "de")
    except UnknownLanguageError as error:
        said = str(error)
    # Assert
    assert (bool(said), str(paper) in said) == (True, False)
