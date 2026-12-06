"""count_words.sh reports its counts with singular/plural nouns by count.

The word-count line of a compile printed "1 figures, 1 tables": the nouns were
fixed plurals. A count of exactly 1 takes the singular, any other count the
plural ("0 figures", "2 tables", "1 word for abstract").

No mocks: each test sources the REAL count_words_display.src (the summary
code count_words.sh sources; it loads no config and needs no yq or texcount)
and runs its real display_counts over count files written into a sandbox
word-count directory.
"""

import os
import re
import subprocess
from pathlib import Path

_DISPLAY = (
    Path(__file__).resolve().parents[4]
    / "scripts/shell/modules/count_words_display.src"
)
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _write_counts(tmp_path, figures, tables, abstract=150, imrd=1234):
    """A sandbox word-count directory holding the given counts."""
    wordcount = tmp_path / "wordcount"
    wordcount.mkdir()
    for key, value in {
        "figure": figures,
        "table": tables,
        "abstract": abstract,
        "imrd": imrd,
    }.items():
        (wordcount / f"{key}_count.txt").write_text(f"{value}\n")
    return wordcount


def _counts_line(tmp_path, wordcount, doc="manuscript"):
    """The line display_counts prints after "Word counts updated:"."""
    env = {
        "HOME": str(tmp_path),
        "PATH": os.environ["PATH"],
        "SCITEX_WRITER_DOC_TYPE": doc,
    }
    script = (
        'echo_success() { echo "SUCC: $1"; }\n'
        f'source "{_DISPLAY}"\n'
        f'SCITEX_WRITER_WORDCOUNT_DIR="{wordcount}"\n'
        "display_counts\n"
    )
    result = subprocess.run(
        ["bash", "-c", script],
        capture_output=True,
        text=True,
        env=env,
        cwd=tmp_path,
        check=True,
    )
    lines = [_ANSI.sub("", line) for line in result.stdout.splitlines()]
    following = lines[lines.index("SUCC:     Word counts updated:") + 1]
    return following.removeprefix("SUCC:").strip()


def test_one_figure_and_one_table_are_singular(tmp_path):
    # Arrange
    wordcount = _write_counts(tmp_path, figures=1, tables=1)
    # Act
    line = _counts_line(tmp_path, wordcount)
    # Assert
    assert line.startswith("1 figure, 1 table, ")


def test_zero_and_several_are_plural(tmp_path):
    # Arrange
    wordcount = _write_counts(tmp_path, figures=0, tables=2)
    # Act
    line = _counts_line(tmp_path, wordcount)
    # Assert
    assert line.startswith("0 figures, 2 tables, ")


def test_one_abstract_word_is_singular(tmp_path):
    # Arrange
    wordcount = _write_counts(tmp_path, figures=2, tables=2, abstract=1)
    # Act
    line = _counts_line(tmp_path, wordcount)
    # Assert
    assert "1 word for abstract" in line


def test_large_counts_keep_thousands_separators(tmp_path):
    # Arrange
    wordcount = _write_counts(tmp_path, figures=2, tables=2, imrd=1234)
    # Act
    line = _counts_line(tmp_path, wordcount)
    # Assert
    assert "1,234 words for main text" in line


def test_supplementary_line_is_singular_for_one(tmp_path):
    # Arrange
    wordcount = _write_counts(tmp_path, figures=1, tables=1)
    # Act
    line = _counts_line(tmp_path, wordcount, doc="supplementary")
    # Assert
    assert line == "1 figure, 1 table"
