#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test__character_count.py

"""A Japanese paper is counted in characters, any other in words.

Real projects copied from the template, the engine's real scripts, no mocks.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "python"))

from _character_count import count_document, is_japanese  # noqa: E402

JAPANESE = {
    "abstract": "\\begin{abstract}\n本研究では、AI を使った。\n\\end{abstract}\n",  # 13
    "introduction": "\\section{はじめに}\n背景を述べる\\cite{Doe2020}。\n",  # 4 + 7
    "methods": "\\section{方法}\n\\input{./01_manuscript/contents/part}\n",  # 2 + 5
    "results": "\\section{結果}\n差は $p < 0.05$ であった。\n",  # 2 + 2 + 6 + 5
    "discussion": "\\section{考察}\n\\term{}は有用だ。\n",  # 2 + 6 + 5
    "part": "手順を書く\n",
}
COUNTS = {
    "abstract": 13,
    "introduction": 11,
    "methods": 7,
    "results": 15,
    "discussion": 13,
}


needs_yq = pytest.mark.skipif(
    shutil.which("yq") is None, reason="the engine needs yq"
)


def make_project(tmp_path, sections):
    """A new project from the template that holds ``sections``."""
    project = tmp_path / "paper"
    for part in ("00_shared", "01_manuscript", "02_supplementary", "config"):
        shutil.copytree(ROOT / part, project / part, symlinks=True)
    (project / "00_shared" / "terms.tex").write_text(
        "\\newcommand{\\term}{SciTeX}\n", encoding="utf-8"
    )
    for name, text in sections.items():
        file = project / "01_manuscript" / "contents" / f"{name}.tex"
        file.write_text(text, encoding="utf-8")
    return project


def set_limits(project, text):
    """Replace the ``limits:`` block, the last one of the config."""
    file = project / "config" / "config_manuscript.yaml"
    kept = file.read_text(encoding="utf-8").split("\nlimits:\n")[0]
    file.write_text(f"{kept}\nlimits:\n{text}", encoding="utf-8")


def count_with_shell(project):
    """Run the step of the compile that counts; its output."""
    # BASH_ENV may change the folder every bash starts in
    env = {k: v for k, v in os.environ.items() if k != "BASH_ENV"}
    env |= {
        "SCITEX_WRITER_DOC_TYPE": "manuscript",
        "SCITEX_WRITER_ENGINE_ROOT": str(ROOT),
        "SCITEX_WRITER_PROJECT_ROOT": str(project),
        "SCITEX_WRITER_LOG_DIR": str(project.parent),
        "SCITEX_WRITER_PYTHON": sys.executable,
    }
    done = subprocess.run(
        ["bash", str(ROOT / "scripts/shell/modules/count_words.sh")],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return re.sub(r"\x1b\[[0-9;]*m", "", done.stdout + done.stderr)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("本研究ではAIを使った", True),
        ("Our tool is called さくら and it reads text", False),
        ("本研究使用人工智能方法", False),
        ("人工智能方法研究报告说明，日语单词“さくら”是樱花，这里只作为例子来引用它而已，"
         "其余全部都是中文内容", False),
        ("Plain English text", False),
        ("0.91", False),
    ],
)  # fmt: skip
def test_what_is_a_japanese_text(text, expected):
    # Arrange
    printed = "".join(text.split())
    # Act
    answer = is_japanese(printed)
    # Assert
    assert answer is expected


def test_each_section_has_the_count_worked_out_by_hand(tmp_path):
    # Arrange
    project = make_project(tmp_path, JAPANESE)
    # Act
    count = count_document(project, "manuscript")
    # Assert
    assert (count.unit, count.sections) == ("characters", COUNTS)


def test_the_folder_of_the_caller_stays(tmp_path):
    # Arrange
    before = Path.cwd()
    # Act
    count_document(make_project(tmp_path, JAPANESE), "manuscript")
    # Assert
    assert Path.cwd() == before


def test_an_english_paper_stays_with_words(tmp_path):
    # Arrange
    project = make_project(tmp_path, {"abstract": "One two three."})
    # Act
    count = count_document(project, "manuscript")
    # Assert
    assert count.unit == "words"


def test_an_untouched_template_stays_with_words(tmp_path):
    # Arrange
    project = make_project(tmp_path, {})
    # Act
    count = count_document(project, "manuscript")
    # Assert
    assert count.unit == "words"


def test_the_setting_wins_over_a_japanese_text(tmp_path):
    # Arrange
    project = make_project(tmp_path, JAPANESE)
    set_limits(project, "  unit: words\n")
    # Act
    count = count_document(project, "manuscript")
    # Assert
    assert count.unit == "words"


def test_the_setting_wins_over_an_english_text(tmp_path):
    # Arrange
    project = make_project(tmp_path, {"abstract": "One two, 3."})
    set_limits(project, "  unit: characters\n")
    # Act
    count = count_document(project, "manuscript")
    # Assert
    assert (count.japanese, count.sections["abstract"]) == (False, 9)


def test_a_wrong_setting_is_named(tmp_path):
    # Arrange
    project = make_project(tmp_path, JAPANESE)
    set_limits(project, "  unit: letters\n")
    # Act
    raises = pytest.raises(ValueError, match="'letters'")
    # Assert
    with raises:
        count_document(project, "manuscript")


@needs_yq
def test_the_compile_writes_the_japanese_line(tmp_path):
    # Arrange
    project = make_project(tmp_path, JAPANESE)
    # Act
    count_with_shell(project)
    line = project / "01_manuscript/contents/wordcounts/line.txt"
    # Assert
    assert line.read_text(encoding="utf-8") == (
        "図 \\noclaim{0} 点、表 \\scitextabletotal{} 点、要旨 \\noclaim{13} 文字、"
        "本文 \\noclaim{46} 文字（はじめに \\noclaim{11}、方法 \\noclaim{7}、"
        "結果 \\noclaim{15}、考察 \\noclaim{13}）%\n"
    )


@needs_yq
def test_the_compile_says_the_japanese_line(tmp_path):
    # Arrange
    project = make_project(tmp_path, JAPANESE)
    # Act
    output = count_with_shell(project)
    # Assert
    assert (
        "図 0 点、表 0 点、要旨 13 文字、本文 46 文字"
        "（はじめに 11、方法 7、結果 15、考察 13）\n"
    ) in output


@needs_yq
def test_the_current_line_needs_no_warning(tmp_path):
    # Arrange
    project = make_project(tmp_path, JAPANESE)
    # Act
    output = count_with_shell(project)
    # Assert
    assert "WARN" not in output


@needs_yq
def test_a_line_the_author_wrote_is_warned_about(tmp_path):
    # Arrange
    own = "\\readwordcount{./01_manuscript/contents/wordcounts/imrd_count.txt} words"
    project = make_project(tmp_path, {**JAPANESE, "wordcount": own})
    # Act
    output = count_with_shell(project)
    # Assert
    assert "01_manuscript/contents/wordcount.tex is an older or your own" in output


@needs_yq
@pytest.mark.skipif(shutil.which("texcount") is None, reason="needs texcount")
def test_an_english_paper_has_the_same_files_as_before(tmp_path):
    # Arrange
    project = make_project(tmp_path, {"abstract": "One two \\cite{a} three."})
    # Act
    count_with_shell(project)
    folder = project / "01_manuscript/contents/wordcounts"
    # Assert
    assert {f.name: f.read_text() for f in folder.iterdir()} == {
        "figure_count.txt": "0\n",
        "table_count.txt": "0\n",
        "abstract_count.txt": "3\n",
        "introduction_count.txt": "0\n",
        "methods_count.txt": "0\n",
        "results_count.txt": "0\n",
        "discussion_count.txt": "0\n",
        "imrd_count.txt": "0\n",
    }


@needs_yq
@pytest.mark.skipif(shutil.which("texcount") is None, reason="needs texcount")
def test_a_paper_that_is_counted_in_words_again_loses_the_japanese_line(tmp_path):
    # Arrange
    project = make_project(tmp_path, JAPANESE)
    count_with_shell(project)
    set_limits(project, "  unit: words\n")
    # Act
    count_with_shell(project)
    # Assert
    assert not (project / "01_manuscript/contents/wordcounts/line.txt").exists()


# EOF
