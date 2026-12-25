#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_tables.py

"""Table conversion handlers: CSV to LaTeX, LaTeX to CSV."""

import re
from pathlib import Path
from typing import Optional


def csv_to_latex(
    csv_path: str,
    output_path: Optional[str] = None,
    caption: Optional[str] = None,
    label: Optional[str] = None,
    longtable: bool = False,
    auto_fit: bool = True,
) -> dict:
    r"""Convert CSV file to LaTeX table.

    Cells are printed as they are written, their special characters escaped. A
    cell with ``$`` or ``\`` is LaTeX of the author and is passed on.
    """
    try:
        from ..._utils._csv_table import (
            escape_latex,
            is_number_column,
            is_verbatim,
            protect_verbatim,
            read_table,
        )

        csv_file = Path(csv_path)
        if not csv_file.exists():
            return {"success": False, "error": f"CSV file not found: {csv_path}"}

        df = read_table(csv_file)
        base_name = csv_file.stem

        alignments = []
        for col in df.columns:
            alignments.append("r" if is_number_column(df[col]) else "l")

        def printed(cell) -> str:
            text = str(cell).strip()
            return protect_verbatim(text) if is_verbatim(text) else escape_latex(text)

        lines = []
        if longtable:
            lines.append("\\begin{longtable}{" + "".join(alignments) + "}")
        else:
            lines.extend(
                [
                    "\\begin{table}[htbp]",
                    "\\centering",
                    "\\begin{tabular}{" + "".join(alignments) + "}",
                ]
            )

        lines.append("\\toprule")
        lines.append(" & ".join([f"\\textbf{{{printed(col)}}}" for col in df.columns]) + " \\\\")
        lines.append("\\midrule")

        for _, row in df.iterrows():
            values = [printed(v) or "--" for v in row]
            lines.append(" & ".join(values) + " \\\\")

        lines.append("\\bottomrule")

        if longtable:
            if caption:
                lines.append(f"\\caption{{{caption}}}")
            if label:
                lines.append(f"\\label{{{label}}}")
            lines.append("\\end{longtable}")
        else:
            lines.append("\\end{tabular}")
            if caption:
                lines.append(f"\\caption{{{caption}}}")
            lines.append(f"\\label{{{label or 'tab:' + base_name}}}")
            lines.append("\\end{table}")

        latex_content = "\n".join(lines)
        if auto_fit and not longtable:
            from ..._utils._csv_latex import _fit_tabular

            latex_content = _fit_tabular(latex_content)
        if output_path:
            Path(output_path).write_text(latex_content, encoding="utf-8")

        return {
            "success": True,
            "latex_content": latex_content,
            "output_path": output_path,
            "rows": len(df),
            "columns": len(df.columns),
        }
    except ImportError:
        return {"success": False, "error": "pandas required: pip install pandas"}
    except Exception as e:
        return {"success": False, "error": str(e)}


#: Lines and colours of a table: commands beside the cells, not text of them.
_RULES = re.compile(
    r"\\(?:toprule|midrule|bottomrule|hline|centering|endhead|endfirsthead|endfoot"
    r"|endlastfoot)(?![a-zA-Z])(?:\[[^\]]*\])?"
    r"|\\(?:cmidrule|cline)(?:\[[^\]]*\])?(?:\([^)]*\))?\{[^}]*\}"
    r"|\\(?:rowcolor|cellcolor)(?:\[[^\]]*\])?\{[^}]*\}"
    r"|\\addlinespace(?:\[[^\]]*\])?"
)
_SPANNING = re.compile(r"\\multicolumn\{(\d+)\}\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}")


def _table_rows(tabular: str) -> list:
    r"""The cells of a ``tabular``, row by row; none of them is dropped."""
    body = re.sub(r"\\end\{tabular\}\Z", "", tabular)
    body = body[len(r"\begin{tabular}") :]
    body = re.sub(r"\A\s*\[[^\]]*\]", "", body).lstrip()
    depth = 0
    for i, letter in enumerate(body):  # the column format may hold braces
        depth += (letter == "{") - (letter == "}")
        if depth == 0:
            body = body[i + 1 :]
            break
    body = re.sub(r"(?<!\\)%.*", "", body)
    rows = []
    for line in re.split(r"\\\\(?:\[[^\]]*\])?|\\tabularnewline", body):
        cells = []
        for cell in re.split(r"(?<!\\)&", _RULES.sub("", line)):
            spans = _SPANNING.search(cell)
            cell = _SPANNING.sub("", cell).strip()
            cell = re.sub(r"\\[a-zA-Z]+\{([^}]*)\}", r"\1", cell)
            cell = re.sub(r"\\([%&#_$])", r"\1", cell)
            if spans and cell.startswith("{") and cell.endswith("}"):
                cell = cell[1:-1]
            cells += [cell] + [""] * (int(spans[1]) - 1 if spans else 0)
        if any(cells):
            rows.append(cells)
    return rows


def latex_to_csv(
    latex_path: str,
    output_path: Optional[str] = None,
    table_index: int = 0,
) -> dict:
    """Convert LaTeX table to CSV."""
    try:
        import pandas as pd

        latex_file = Path(latex_path)
        if not latex_file.exists():
            return {"success": False, "error": f"LaTeX file not found: {latex_path}"}

        content = latex_file.read_text(encoding="utf-8")
        pattern = r"\\begin\{tabular\}.*?\\end\{tabular\}"
        matches = list(re.finditer(pattern, content, re.DOTALL))

        if not matches:
            return {"success": False, "error": "No tabular environment found"}
        if table_index >= len(matches):
            return {
                "success": False,
                "error": f"Table index {table_index} out of range",
            }

        rows = _table_rows(matches[table_index].group())
        if not rows:
            return {"success": False, "error": "Could not parse table"}

        width = max(map(len, rows))
        rows = [row + [""] * (width - len(row)) for row in rows]
        df = pd.DataFrame(rows[1:], columns=rows[0])
        if output_path:
            df.to_csv(output_path, index=False)

        return {
            "success": True,
            "rows": len(df),
            "columns": list(df.columns),
            "preview": df.head(5).to_dict() if df.columns.is_unique else rows[1:6],
            "output_path": output_path,
        }
    except ImportError:
        return {"success": False, "error": "pandas required: pip install pandas"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# EOF
