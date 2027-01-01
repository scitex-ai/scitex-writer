"""Run the real dependency and word-count scripts with a limited PATH."""

import os
import shutil
import site
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
MODULES = ROOT / "scripts/shell/modules"


@pytest.fixture
def project(tmp_path):
    contents = tmp_path / "01_manuscript/contents"
    counts = contents / "wordcounts"
    counts.mkdir(parents=True)
    (contents / "abstract.tex").write_text("Three simple words.\n")
    (contents / "results.tex").write_text("\\begin{figure}\n\\end{figure}\n")
    (counts / "abstract_count.txt").write_text("99\n")
    return tmp_path


def run_module(project, script, engine, *extra_tools, asset_counts_only=False):
    bin_dir = project / "bin"
    bin_dir.mkdir()
    tools = (
        "bash basename cat cut date dirname find git grep head hostname mkdir "
        "mktemp realpath rm sed tail timeout touch tr yq"
    ).split()
    for name in [*tools, *extra_tools]:
        path = shutil.which(name)
        if path is None:
            pytest.skip(f"{name} is required for this test")
        (bin_dir / name).symlink_to(path)
    if shutil.which("jq"):
        (bin_dir / "jq").symlink_to(shutil.which("jq"))
    (bin_dir / "python3").symlink_to(sys.executable)
    # The isolated python3 symlink can lose its original venv's package paths.
    env = {
        "HOME": str(project),
        "PATH": str(bin_dir),
        "PYTHONPATH": os.pathsep.join(site.getsitepackages()),
        "SCITEX_WRITER_PYTHON": sys.executable,
        "SCITEX_WRITER_PROJECT_ROOT": str(project),
        "SCITEX_WRITER_DOC_TYPE": "manuscript",
        "SCITEX_WRITER_LOG_DIR": str(project),
        "SCITEX_WRITER_SELECTED_ENGINE": engine,
        "SCITEX_WRITER_WORDCOUNT_STATUS_FILE": str(project / "wordcount-unavailable"),
        "SCITEX_WRITER_ASSET_COUNTS_ONLY": str(asset_counts_only).lower(),
    }
    return subprocess.run(
        ["bash", str(MODULES / script)],
        cwd=project,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=15,
    )


def test_tectonic_passes_dependency_check_without_tex_live(project):
    # Arrange
    engine = "tectonic"
    # Act
    result = run_module(project, "check_dependancy_commands.sh", engine, "tectonic")
    # Assert
    assert result.returncode == 0 and "tectonic             ✓" in result.stdout, (
        result.stdout
    )


@pytest.mark.parametrize("engine", ["3pass", "latexmk", ""])
def test_native_dependency_checks_still_require_tex_live(project, engine):
    # Arrange
    expected = "Missing required tools: pdflatex, bibtex, latexdiff, texcount\x1b"
    # Act
    result = run_module(project, "check_dependancy_commands.sh", engine)
    # Assert
    assert result.returncode == 1 and expected in result.stdout, result.stdout


def test_tectonic_preserves_counts_until_the_layout_has_been_checked(project):
    # Arrange
    counts = project / "01_manuscript/contents/wordcounts"
    author_file = counts / "author.txt"
    author_file.write_text("Keep this file.\n")
    # Act
    result = run_module(project, "count_words.sh", "tectonic")
    # Assert
    assert (
        result.returncode,
        "Word count warning:" in result.stdout,
        (project / "wordcount-unavailable").is_file(),
        {p.name: p.read_text() for p in counts.iterdir()},
    ) == (
        0,
        True,
        True,
        {"abstract_count.txt": "99\n", "author.txt": "Keep this file.\n"},
    ), result.stdout


def test_asset_count_step_keeps_prior_word_totals(project):
    # Arrange
    counts = project / "01_manuscript/contents/wordcounts"

    # Act
    result = run_module(project, "count_words.sh", "tectonic", asset_counts_only=True)

    # Assert
    assert (result.returncode, {p.name: p.read_text() for p in counts.iterdir()}) == (
        0,
        {
            "figure_count.txt": "1\n",
            "table_count.txt": "0\n",
            "abstract_count.txt": "99\n",
        },
    ), result.stdout


def test_tectonic_uses_texcount_when_available(project):
    # Arrange
    counts = project / "01_manuscript/contents/wordcounts"
    # Act
    result = run_module(project, "count_words.sh", "tectonic", "texcount")
    # Assert
    assert (result.returncode, (counts / "abstract_count.txt").read_text()) == (
        0,
        "3\n",
    ), result.stdout
