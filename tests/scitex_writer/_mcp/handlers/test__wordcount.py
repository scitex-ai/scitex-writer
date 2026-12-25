#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_mcp/handlers/test__wordcount.py

"""Tests for the word-count handler (pure-Python count_words engine)."""

import shutil
from pathlib import Path

import pytest

from scitex_writer._mcp.handlers import _wordcount

REPO = Path(__file__).resolve().parents[4]


class TestCountWordsErrors:
    def test_invalid_doc_type_returns_actionable_error(self):
        # Arrange
        bad_doc_type = "poster"
        # Act
        result = _wordcount.count_words(".", bad_doc_type)
        # Assert
        assert result["success"] is False and "poster" in result["error"]

    def test_missing_config_returns_error_with_hint(self, tmp_path):
        # Arrange
        (tmp_path / "01_manuscript").mkdir()
        # Act
        result = _wordcount.count_words(str(tmp_path), "manuscript")
        # Assert
        assert result["success"] is False and "Config not found" in result["error"]


class TestResolveHelper:
    def test_resolve_strips_leading_dot_slash(self, tmp_path):
        # Arrange
        rel = "./01_manuscript/contents/wordcounts"
        # Act
        resolved = _wordcount._resolve(tmp_path, rel)
        # Assert
        assert resolved == (tmp_path / "01_manuscript/contents/wordcounts").resolve()

    def test_resolve_returns_none_for_empty(self, tmp_path):
        # Arrange
        rel = None
        # Act
        resolved = _wordcount._resolve(tmp_path, rel)
        # Assert
        assert resolved is None


class TestCountElementsHelper:
    def test_count_elements_excludes_headers_and_final(self, tmp_path):
        # Arrange
        for name in ["01_a.tex", "02_b.tex", "00_Figures_Header.tex", "FINAL.tex"]:
            (tmp_path / name).write_text("x")
        # Act
        n = _wordcount._count_elements(tmp_path)
        # Assert
        assert n == 2

    def test_count_elements_missing_dir_returns_zero(self, tmp_path):
        # Arrange
        missing = tmp_path / "nope"
        # Act
        n = _wordcount._count_elements(missing)
        # Assert
        assert n == 0


class TestCountWordsTexcountHelper:
    def test_missing_section_file_counts_zero(self, tmp_path):
        # Arrange
        absent = tmp_path / "abstract.tex"
        # Act
        n = _wordcount._count_words_texcount("texcount", absent)
        # Assert
        assert n == 0


@pytest.mark.skipif(not shutil.which("texcount"), reason="needs texcount")
class TestUnwrittenSections:
    def test_a_sample_text_counts_as_no_words(self, tmp_path):
        # Arrange
        for name in ("config", "00_shared", "01_manuscript"):
            shutil.copytree(REPO / name, tmp_path / name, symlinks=True)
        # Act
        result = _wordcount.count_words(str(tmp_path), "manuscript")
        # Assert
        assert result["total"] == 0

    def test_an_english_paper_says_words(self, tmp_path):
        # Arrange
        for name in ("config", "00_shared", "01_manuscript"):
            shutil.copytree(REPO / name, tmp_path / name, symlinks=True)
        abstract = tmp_path / "01_manuscript/contents/abstract.tex"
        abstract.write_text("One two three.")
        # Act
        result = _wordcount.count_words(str(tmp_path), "manuscript")
        # Assert
        assert (result["unit"], result["counts"]["abstract"]) == ("words", 3)


class TestJapaneseText:
    """Counted in characters; texcount is not needed."""

    @pytest.fixture
    def result(self, tmp_path):
        for name in ("config", "00_shared", "01_manuscript"):
            shutil.copytree(REPO / name, tmp_path / name, symlinks=True)
        contents = tmp_path / "01_manuscript" / "contents"
        abstract = "\\begin{abstract}本研究では、AI を使った。\\end{abstract}"
        (contents / "abstract.tex").write_text(abstract, encoding="utf-8")
        methods = "\\section{方法}手順を書く。"
        (contents / "methods.tex").write_text(methods, encoding="utf-8")
        return _wordcount.count_words(str(tmp_path), "manuscript")

    def test_the_result_says_the_unit(self, result):
        # Arrange
        key = "unit"
        # Act
        unit = result[key]
        # Assert
        assert unit == "characters"

    def test_the_counts_are_characters(self, result):
        # Arrange
        keys = ("abstract", "methods", "imrd")
        # Act
        counts = tuple(result["counts"][key] for key in keys)
        # Assert
        assert counts == (13, 8, 8)

    def test_a_wrong_unit_is_an_error_that_names_it(self, tmp_path):
        # Arrange
        for name in ("config", "00_shared", "01_manuscript"):
            shutil.copytree(REPO / name, tmp_path / name, symlinks=True)
        config = tmp_path / "config" / "config_manuscript.yaml"
        text = config.read_text(encoding="utf-8")
        config.write_text(text.replace("unit: auto", "unit: pages"), encoding="utf-8")
        # Act
        result = _wordcount.count_words(str(tmp_path), "manuscript")
        # Assert
        assert result["success"] is False and "'pages'" in result["error"]


if __name__ == "__main__":
    import sys

    sys.exit(pytest.main([__file__, "-v"]))

# EOF
