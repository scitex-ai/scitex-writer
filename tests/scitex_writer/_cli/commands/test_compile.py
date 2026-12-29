"""Smoke test: `scitex_writer._cli.commands.compile` imports cleanly."""

import importlib
import json
import subprocess
import sys

import pytest


def test_module_exposes_compile_group():
    # Arrange
    # Act
    module = importlib.import_module("scitex_writer._cli.commands.compile")
    # Assert
    assert hasattr(module, "compile_group")


def test_compile_group_has_expected_subcommands():
    # Arrange
    from scitex_writer._cli.commands.compile import compile_group

    # Act
    names = set(compile_group.commands.keys())
    # Assert
    assert {"manuscript", "supplementary", "revision", "content"} <= names


def test_compile_group_exposes_ported_engine_leaves():
    # Arrange -- the shell-port slice-6 pipelines (process_diff / process_archive)
    from scitex_writer._cli.commands.compile import compile_group

    # Act
    names = set(compile_group.commands.keys())
    # Assert
    assert {"diff", "archive"} <= names


@pytest.mark.parametrize("command", ["manuscript", "supplementary"])
def test_unknown_language_ends_with_a_message(tmp_path, command):
    # Arrange
    (tmp_path / "00_shared").mkdir()
    (tmp_path / "config.yaml").write_text("languages: {original: en, others: [ja]}\n")
    args = [sys.executable, "-m", "scitex_writer", "compile", command]
    # Act
    done = subprocess.run(
        [*args, "-p", str(tmp_path), "--language", "fr"], capture_output=True, text=True
    )
    # Assert
    assert (done.returncode, "no 'fr'" in done.stderr) == (1, True)


@pytest.mark.parametrize("command", ["manuscript", "supplementary"])
def test_dry_run_names_the_language(tmp_path, command):
    # Arrange
    args = [sys.executable, "-m", "scitex_writer", "compile", command]
    # Act
    done = subprocess.run(
        [*args, "-p", str(tmp_path), "--language", "ja", "--dry-run", "--json"],
        capture_output=True,
        text=True,
    )
    # Assert
    assert json.loads(done.stdout)["language"] == "ja"


def test_successful_compile_shows_omitted_word_count(capsys):
    # Arrange
    from scitex_writer._cli._helpers import _print_compile_result
    from scitex_writer._compile._parser import parse_output

    warning = "texcount is unavailable. Omitting the generated word-count block."
    _, warnings = parse_output(f"WARN: Word count warning: {warning}", "")

    # Act
    status = _print_compile_result(
        {"success": True, "pdf_path": "paper.pdf", "warnings": warnings}, as_json=False
    )
    output = capsys.readouterr()

    # Assert
    assert (status, output.out, output.err) == (
        0,
        "PDF: paper.pdf\n",
        f"Warning: {warning}\n",
    )
