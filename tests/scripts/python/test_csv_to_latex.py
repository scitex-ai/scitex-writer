#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: csv_to_latex.py

import os
import sys
from pathlib import Path

import pytest

# Add scripts/python to path for imports
ROOT_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

pytest.importorskip("pandas")

from csv_to_latex import csv_to_latex, escape_latex  # noqa: E402


class TestEscapeLatex:
    """Test LaTeX special character escaping."""

    def test_escape_latex_ampersand(self):
        """Should escape ampersand."""
        # Arrange
        # Act
        result = escape_latex("A & B")
        # Assert
        assert result == r"A \& B"

    def test_escape_latex_percent(self):
        """Should escape percent sign."""
        # Arrange
        # Act
        result = escape_latex("50%")
        # Assert
        assert result == r"50\%"

    def test_escape_latex_underscore(self):
        """Should escape underscore."""
        # Arrange
        # Act
        result = escape_latex("a_b")
        # Assert
        assert result == r"a\_b"

    def test_escape_latex_hash(self):
        """Should escape hash/pound sign."""
        # Arrange
        # Act
        result = escape_latex("#1")
        # Assert
        assert result == r"\#1"

    def test_escape_latex_dollar(self):
        """Should escape dollar sign."""
        # Arrange
        # Act
        result = escape_latex("$100")
        # Assert
        assert result == r"\$100"

    def test_escape_latex_backslash(self):
        """Should escape backslash."""
        # Arrange
        # Act
        result = escape_latex("a\\b")
        # Braces in \textbackslash{} also get escaped
        # Assert
        assert result == r"a\textbackslash\{\}b"

    def test_escape_latex_braces(self):
        """Should escape curly braces."""
        # Arrange
        # Act
        result = escape_latex("a{b}c")
        # Assert
        assert result == r"a\{b\}c"

    def test_escape_latex_tilde(self):
        """Should escape tilde."""
        # Arrange
        # Act
        result = escape_latex("a~b")
        # Assert
        assert result == r"a\textasciitilde{}b"

    def test_escape_latex_caret(self):
        """Should escape caret."""
        # Arrange
        # Act
        result = escape_latex("a^b")
        # Assert
        assert result == r"a\textasciicircum{}b"

    def test_escape_latex_nan(self):
        """Should handle pandas NaN values."""
        # Arrange
        # Act
        result = escape_latex(float("nan"))
        # Assert
        assert result == ""

    def test_escape_latex_none(self):
        """Should handle None values."""
        # Arrange
        # Act
        result = escape_latex(None)
        # Assert
        assert result == ""

    def test_escape_latex_multiple_chars(self):
        """Should escape multiple special characters."""
        # Arrange
        # Act
        result = escape_latex("A & B: 50% #1")
        # Assert
        assert result == r"A \& B: 50\% \#1"

    def test_escape_latex_numeric_input(self):
        """Should convert numbers to strings and escape."""
        # Arrange
        # Act
        result = escape_latex(42)
        # Assert
        assert result == "42"

    def test_escape_latex_empty_string(self):
        """Should handle empty strings."""
        # Arrange
        # Act
        result = escape_latex("")
        # Assert
        assert result == ""


class TestCsvToLatex:
    """Test full CSV to LaTeX conversion."""

    def test_csv_to_latex_creates_file(self, tmp_path):
        """Should create output LaTeX file."""
        # Create test CSV
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("Name,Age\nAlice,30\nBob,25")

        output_file = tmp_path / "output.tex"

        # Act
        result = csv_to_latex(csv_file, output_file)

        # Assert
        assert (result is True) and (output_file.exists())

    def test_csv_to_latex_contains_tabular(self, tmp_path):
        """Output should contain tabular environment."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("A,B\n1,2")

        output_file = tmp_path / "output.tex"
        csv_to_latex(csv_file, output_file)

        # Act
        content = output_file.read_text()
        # Assert
        assert ('\\begin{tabular}' in content) and ('\\end{tabular}' in content)

    def test_csv_to_latex_contains_headers(self, tmp_path):
        """Output should contain bold headers."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("Name,Age\nAlice,30")

        output_file = tmp_path / "output.tex"
        csv_to_latex(csv_file, output_file)

        # Act
        content = output_file.read_text()
        # Headers should be bold and title-cased
        # Assert
        assert ('\\textbf{Name}' in content) and ('\\textbf{Age}' in content)

    def test_csv_to_latex_contains_data(self, tmp_path):
        """Output should contain table data."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("Name,Value\nTest,42")

        output_file = tmp_path / "output.tex"
        csv_to_latex(csv_file, output_file)

        # Act
        content = output_file.read_text()
        # Assert
        assert ('Test' in content) and ('42' in content)

    def test_csv_to_latex_escapes_special_chars(self, tmp_path):
        """Should escape LaTeX special characters in data."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("Text\nA & B")

        output_file = tmp_path / "output.tex"
        csv_to_latex(csv_file, output_file)

        # Act
        content = output_file.read_text()
        # Ampersand should be escaped
        # Assert
        assert r"\&" in content

    def test_csv_to_latex_contains_table_env(self, tmp_path):
        """Output should contain table environment."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("A\n1")

        output_file = tmp_path / "output.tex"
        csv_to_latex(csv_file, output_file)

        # Act
        content = output_file.read_text()
        # Assert
        assert ('\\begin{table}' in content) and ('\\end{table}' in content)

    def test_csv_to_latex_contains_caption(self, tmp_path):
        """Output should contain caption."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("A\n1")

        output_file = tmp_path / "output.tex"
        csv_to_latex(csv_file, output_file)

        # Act
        content = output_file.read_text()
        # Assert
        assert r"\caption{" in content

    def test_csv_to_latex_custom_caption(self, tmp_path):
        """Should use custom caption if provided."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("A\n1")

        output_file = tmp_path / "output.tex"
        custom_caption = "My Custom Caption"
        csv_to_latex(csv_file, output_file, caption=custom_caption)

        # Act
        content = output_file.read_text()
        # Assert
        assert custom_caption in content

    def test_csv_to_latex_custom_label(self, tmp_path):
        """Should use custom label if provided."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("A\n1")

        output_file = tmp_path / "output.tex"
        custom_label = "tab:mylabel"
        csv_to_latex(csv_file, output_file, label=custom_label)

        # Act
        content = output_file.read_text()
        # Assert
        assert r"\label{tab:mylabel}" in content

    def test_csv_to_latex_invalid_csv(self, tmp_path):
        """Should return False for invalid CSV."""
        # Arrange
        csv_file = tmp_path / "nonexistent.csv"
        output_file = tmp_path / "output.tex"

        # Act
        result = csv_to_latex(csv_file, output_file)

        # Assert
        assert (result is False) and (not output_file.exists())

    def test_csv_to_latex_contains_booktabs(self, tmp_path):
        """Should use booktabs rules (toprule, midrule, bottomrule)."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("A,B\n1,2")

        output_file = tmp_path / "output.tex"
        csv_to_latex(csv_file, output_file)

        # Act
        content = output_file.read_text()
        # Assert
        assert ('\\toprule' in content) and ('\\midrule' in content) and ('\\bottomrule' in content)

    def test_csv_to_latex_number_formatting(self, tmp_path):
        """Numbers are printed as the CSV has them."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("Value\n3.14159\n42.0")

        output_file = tmp_path / "output.tex"
        csv_to_latex(csv_file, output_file)

        # Act
        content = output_file.read_text()
        # Assert
        assert ('\n3.14159 ' in content) and ('\n42.0 ' in content)

    def test_csv_to_latex_column_alignment(self, tmp_path):
        """Should align numeric columns right."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("Name,Age\nAlice,30")

        output_file = tmp_path / "output.tex"
        csv_to_latex(csv_file, output_file)

        # Act
        content = output_file.read_text()
        # Should have tabular with alignment spec (l for text, r for numbers)
        # Assert
        assert r"\begin{tabular}{" in content

    def test_csv_to_latex_handles_missing_values(self, tmp_path):
        """Should handle missing/NaN values."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("A,B\n1,\n,3")

        output_file = tmp_path / "output.tex"
        csv_to_latex(csv_file, output_file)

        # Act
        content = output_file.read_text()
        # Missing values should be represented (as --)
        # Assert
        assert "--" in content

    def test_csv_to_latex_truncation_message(self, tmp_path):
        """Should add truncation message for large tables."""
        # Create CSV with many rows
        # Arrange
        lines = ["Value"] + [str(i) for i in range(50)]
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("\n".join(lines))

        output_file = tmp_path / "output.tex"
        csv_to_latex(csv_file, output_file, max_rows=10)

        # Act
        content = output_file.read_text()
        # Should mention truncation
        # Assert
        assert "truncated" in content.lower() or "omitted" in content.lower()

    def test_csv_to_latex_preserves_acronym_header(self, tmp_path):
        """Header acronyms are not title-cased (ROC-AUC stays ROC-AUC)."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("ROC-AUC\n0.9")
        output_file = tmp_path / "output.tex"
        csv_to_latex(csv_file, output_file)
        # Act
        content = output_file.read_text()
        # Assert
        assert "\\textbf{ROC-AUC}" in content

    def test_csv_to_latex_math_header_verbatim(self, tmp_path):
        """A header carrying $...$ math is passed through unescaped."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("$R^2$\n0.8")
        output_file = tmp_path / "output.tex"
        csv_to_latex(csv_file, output_file)
        # Act
        content = output_file.read_text()
        # Assert
        assert "\\textbf{$R^2$}" in content

    def test_csv_to_latex_math_cell_verbatim(self, tmp_path):
        """A cell carrying $...$ math is passed through unescaped."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("stat\n$p<0.001$")
        output_file = tmp_path / "output.tex"
        csv_to_latex(csv_file, output_file)
        # Act
        content = output_file.read_text()
        # Assert
        assert "$p<0.001$" in content

    def test_csv_to_latex_zebra_stripe_uses_dark_aware_color(self, tmp_path):
        """Zebra stripe uses the dark-aware `lightgray` theme color, not a
        literal gray!10 (which stays light and hides text in dark mode)."""
        # Arrange
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("Name,Age\nAlice,30\nBob,25\nCarol,40")
        output_file = tmp_path / "output.tex"
        csv_to_latex(csv_file, output_file)
        # Act
        content = output_file.read_text()
        # Assert
        assert ("\\rowcolor{lightgray}" in content) and ("gray!10" not in content)


class TestDecimalAlignment:
    """End-to-end: the numbers of a column are not padded."""

    def test_a_shorter_value_gets_no_zeros(self, tmp_path):
        """0.35 stays 0.35 when the column also has 0.333."""
        # Arrange
        csv_file = tmp_path / "auc.csv"
        csv_file.write_text("AUC\n0.333\n0.35")
        output_file = tmp_path / "out.tex"
        csv_to_latex(csv_file, output_file)
        # Act
        content = output_file.read_text()
        # Assert
        assert "0.35 " in content and "0.350" not in content

    def test_all_integer_column_not_padded(self, tmp_path):
        """A pure count column keeps bare integers (no 288.000)."""
        # Arrange
        csv_file = tmp_path / "n.csv"
        csv_file.write_text("n_SZ\n288\n100")
        output_file = tmp_path / "out.tex"
        csv_to_latex(csv_file, output_file)
        # Act
        content = output_file.read_text()
        # Assert
        assert "288.000" not in content

    def test_default_caption_preserves_acronym_casing(self, tmp_path):
        """The auto-caption is not title-cased (ROC-AUC, not Roc-Auc)."""
        # Arrange
        csv_file = tmp_path / "05_ROC_AUC.csv"
        csv_file.write_text("AUC\n0.9")
        output_file = tmp_path / "out.tex"
        csv_to_latex(csv_file, output_file)
        # Act
        content = output_file.read_text()
        # Assert
        assert "Roc Auc" not in content


if __name__ == "__main__":
    pytest.main([os.path.abspath(__file__), "-v"])
