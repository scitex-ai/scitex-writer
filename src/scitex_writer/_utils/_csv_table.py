#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_csv_table.py

r"""The single CSV -> LaTeX table backend of the writer engine (pandas).

Absorbs ``scripts/python/csv_to_latex.py`` into the package and REPLACES the
shell engine's 4-way backend selection (``csv2latex`` binary / python+pandas /
python-basic / AWK fallback) with ONE pandas backend.

Why one backend (card writer-csv-latex-verbatim-all-backends): the whole-cell
verbatim passthrough -- a header/cell carrying ``$`` (math) or ``\`` (a LaTeX
command) is emitted as authored, never escaped -- lived ONLY in the Python
backend. Whenever the shell picked ``csv2latex`` (it is preferred when the
binary is installed) or fell through to AWK, ``$p<0.001$`` was silently
mangled/escaped. Collapsing to one backend makes the passthrough universal by
construction: there is no other path left to lose it.

Emitted structure (parity with the shell + the old Python script):
``\pdfbookmark[2]{Table N --- Title}{table_<base>}`` -> ``table`` float ->
``\footnotesize`` -> column-count-dependent ``\tabcolsep`` -> shrink-to-fit
``\resizebox`` -> ``booktabs`` tabular (bold header, zebra ``\rowcolor``) ->
caption (author's, or a generated default) -> ``\label{tab:<base>}`` emitted
ONLY when the caption does not already carry one.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional, Union

from ._caption_title import caption_title, float_bookmark  # noqa: F401 -- caption_title re-exported

MAX_ROWS = 30
"""Data rows shown before the table is truncated with an omitted-rows marker."""


_ESCAPES = (
    ("\\", r"\textbackslash{}"),  # must be first
    ("&", r"\&"),
    ("%", r"\%"),
    ("$", r"\$"),
    ("#", r"\#"),
    ("_", r"\_"),
    ("{", r"\{"),
    ("}", r"\}"),
    ("~", r"\textasciitilde{}"),
    ("^", r"\textasciicircum{}"),
    ("|", r"\textbar{}"),
    ("<", r"\textless{}"),
    (">", r"\textgreater{}"),
)


def escape_latex(text) -> str:
    """Escape LaTeX-special characters in a plain (non-verbatim) value."""
    import pandas as pd

    if pd.isna(text):
        return ""
    text = str(text)
    for old, new in _ESCAPES:
        text = text.replace(old, new)
    return text


def is_verbatim(value) -> bool:
    r"""True if a header/cell already carries explicit LaTeX or math.

    A value containing ``$`` (math) or ``\`` (a LaTeX command) is authored
    intentionally -- pass it through verbatim (no escaping or
    title-casing) so ``$R^2$``, ``$p<0.001$`` or ``\textit{r}`` render. Plain
    values are still escaped (safe). A rare literal ``$`` in plain data must be
    escaped by the author as ``\$``.
    """
    text = str(value)
    return "$" in text or "\\" in text


# In a verbatim cell these are NEVER valid unescaped, and each corrupts the
# table SILENTLY rather than erroring: a bare `%` comments out the rest of the
# row (including its `\\` terminator, so the next row is swallowed too), and a
# bare `&` opens a phantom column. Escaping them is therefore always the
# author's intent -- unlike `$`/`\`/`_`/`^`, which carry meaning in math and
# must survive untouched.
_VERBATIM_UNSAFE_RE = re.compile(r"(?<!\\)([%&])")


def protect_verbatim(text: str) -> str:
    r"""Escape the silently-corrupting chars inside an authored-LaTeX cell.

    A MIXED cell -- prose next to math, e.g. ``5% ($p<0.05$)`` -- is verbatim
    (it contains ``$``), so a naive passthrough left its ``%`` bare and LaTeX
    ate the rest of the row. Already-escaped ``\%`` / ``\&`` are left alone.
    """
    return _VERBATIM_UNSAFE_RE.sub(r"\\\1", text)


_NO_VALUE = set("NA N/A n/a NaN nan None NULL null -- - \u2013 \u2014 \u2212".split()) | {""}
_ONE = (
    r"[+\-\u2212\u2013]?(?:(?:0|[1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+)(?:\.\d*)?|\.\d+)"
    r"(?:[eE][+\-\u2212]?\d+)?"
)
#: A number as people write it: <0.001, 1,234,567, 12.50%, 3.0E-10, 7.0 ± 1.1.
#: 007 and 12-14 are names.
_NUMBER = re.compile(
    rf"(?:[<>=≤≥~≈]\s*)?{_ONE}(?:\s*(?:±|\+/-)\s*{_ONE})?\s*%?|[+-]?inf(?:inity)?", re.I
)


#: A cell that holds one number written by a macro: a claim value or siunitx.
_NUMBER_MACRO = re.compile(
    r"[<>]?\s*\\(?:clewval|vclaim|num)(?:\[[^\]]*\])?\{[^{}]*\}\s*(?:\\?%)?"
)


def read_table(csv_path: Union[str, Path]):
    """The CSV as text: every cell as it is written, an empty one as ``""``."""
    import pandas as pd

    return pd.read_csv(csv_path, dtype=str, keep_default_na=False)


def is_number_column(values) -> bool:
    """True when every cell that holds a value is a number (it is right-aligned).

    >>> is_number_column(["<0.001", "0.04", "N/A"]), is_number_column(["007", "12-14"])
    (True, False)
    >>> is_number_column([r"\\clewval{n_seizures}", r"\\num{1497}"])
    True
    """
    cells = (str(value).strip() for value in values)
    return all(
        cell in _NO_VALUE or _NUMBER.fullmatch(cell) or _NUMBER_MACRO.fullmatch(cell)
        for cell in cells
    )


_LONG_NUMBER = re.compile(r"([+\-\u2212]?)([1-9]\d{3,})(\.\d+)?")
#: Headers of columns whose long numbers are names, not amounts.
_NAME_HEADER = re.compile(
    r"(?<![a-z])(ids?|years?|dates?|seeds?|jobs?|codes?|ports?|versions?|pmids?|pmcids?|dois?"
    r"|no|numbers?|zip|postcodes?|phones?|accessions?|serials?|refs?)(?![a-z])",
    re.I,
)
_NAME_HEADER_CAMEL = re.compile(r"(?<=[a-z])I[Dd]s?$")


def is_amount_column(header, values) -> bool:
    """True when long numbers of this column are amounts: 1000 is printed as 1,000.

    Not a column with a name in its header (ID, year, seed ...), nor one whose
    long numbers could all be years.

    >>> is_amount_column("Windows", ["980", "1497"]), is_amount_column("Year", ["2024"])
    (True, False)
    """
    header, cells = str(header).replace("_", " "), [str(v).strip() for v in values]
    if _NAME_HEADER.search(header) or _NAME_HEADER_CAMEL.search(header):
        return False
    if not is_number_column(cells):
        return False
    long = [c for c in cells if _LONG_NUMBER.fullmatch(c)]
    return any(not re.fullmatch(r"(?:1[89]|20)\d\d", c) for c in long)


def group_thousands(text: str) -> str:
    """The same digits with commas: 1234567.5 -> 1,234,567.5; other text unchanged.

    >>> group_thousands("21212"), group_thousands("007"), group_thousands("1e5")
    ('21,212', '007', '1e5')
    """
    match = _LONG_NUMBER.fullmatch(text.strip())
    if not match:
        return text
    sign, whole, decimals = match.groups()
    return f"{sign}{int(whole):,}{decimals or ''}"


def _render_cell(val, amount: bool = False) -> str:
    """One data cell as it is written: a number is neither rounded nor padded.

    In a column of amounts it gets its thousands separators.
    """
    import pandas as pd

    if not pd.notna(val) or not str(val).strip():
        return "--"
    if is_verbatim(val):
        return protect_verbatim(str(val))
    if amount:
        val = group_thousands(str(val))
    return escape_latex(str(val).strip())


def _render_header(col) -> str:
    r"""One header cell: verbatim if authored LaTeX/math, else escaped.

    Underscores become spaces (``mean_iou`` -> ``mean iou``). NOT title-cased:
    acronyms must survive as authored (``ROC-AUC`` stays ``ROC-AUC``).
    """
    if is_verbatim(col):
        header = protect_verbatim(str(col))
    else:
        header = escape_latex(col).replace("\\_", " ")
    return f"\\textbf{{{header}}}"


def split_table_name(base_name: str):
    """Split ``01_seizure_count`` into ``("1", "seizure count")``.

    Falls back to ``(base_name, base_name)`` when the stem carries no leading
    ``NN_`` number -- exactly the shell's behaviour.
    """
    match = re.match(r"^(\d+)_(.*)$", base_name)
    if not match:
        return base_name, base_name
    number = match.group(1).lstrip("0") or "0"
    return number, match.group(2).replace("_", " ")


def _tabcolsep(num_columns: int) -> str:
    """Half the room between two columns; less in a wide table."""
    return "4pt" if num_columns > 4 else "6pt"


def _column_format(alignments: list) -> str:
    r"""The columns of the tabular, with more room between a number and a text.

    A number that ends where the next cell starts reads as one with it: "24" and
    "512.30" as 24 512.30, an empty cell and "3.45" as minus 3.45. So a wide
    table has 8pt between two columns, and 16pt where a right-aligned column
    meets a left-aligned one. The room belongs to the cell: the stripe of a row
    has no gap. Up to four columns have 12pt everywhere.
    """
    columns = "".join(alignments)
    if len(alignments) > 4:
        columns = columns.replace("rl", r"r>{\hspace{8pt}}l")
    return columns


def render_csv_table(
    csv_path: Union[str, Path],
    caption: Optional[str] = None,
    label: Optional[str] = None,
    max_rows: int = MAX_ROWS,
) -> str:
    r"""Render one CSV file as a complete LaTeX ``table`` float.

    Parameters
    ----------
    csv_path : str or Path
        The CSV to render. Its stem (``01_seizure_count``) supplies the table
        number, the default caption text and the default label.
    caption : str, optional
        The author's caption BLOCK (a full ``\caption{...}``, typically the
        sibling ``NN_name.tex``). When absent a default caption is generated.
    label : str, optional
        Overrides the default ``tab:<stem>`` label. A label is emitted ONLY when
        the caption does not already carry a ``\label{tab:`` of its own -- so an
        author-supplied label is never duplicated.
    max_rows : int
        Data rows shown before truncation (default 30). Truncated tables keep
        the first ``max_rows - 2`` and the last 2 rows around an
        "... N rows omitted ..." marker, and the note is appended to the caption.

    Returns
    -------
    str
        The LaTeX table float (no trailing newline).

    Raises
    ------
    FileNotFoundError
        If ``csv_path`` does not exist (fail-loud: never a silent empty table).
    """
    import pandas as pd

    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    df = read_table(csv_path)
    original_rows = len(df)
    truncated = original_rows > max_rows
    marker = max_rows - 2 if truncated and max_rows > 5 else None
    if truncated:
        if marker is not None:
            separator = pd.DataFrame([["..."] * len(df.columns)], columns=df.columns)
            df = pd.concat(
                [df.head(max_rows - 2), separator, df.tail(2)], ignore_index=True
            )
        else:
            df = df.head(max_rows)

    base_name = csv_path.stem
    table_number, table_clean_name = split_table_name(base_name)

    alignments, amounts = [], {}
    for position, col in enumerate(df.columns):
        rows = df[col] if marker is None else df[col].drop(index=marker)
        alignments.append("r" if is_number_column(rows) else "l")
        # The first column names the rows, so its numbers stay as written.
        amounts[col] = position > 0 and is_amount_column(col, rows)

    lines = [
        *float_bookmark("table", caption_title(caption), f"table_{base_name}"),
        "\\begin{table}[htbp]",
        "\\centering",
        "\\footnotesize",
        f"\\setlength{{\\tabcolsep}}{{{_tabcolsep(len(df.columns))}}}",
        # Shrink-to-fit ONLY: a too-wide table scales down to \linewidth; a
        # narrow one keeps its natural width (never stretched).
        "\\resizebox{\\ifdim\\width>\\linewidth\\linewidth\\else\\width\\fi}{!}{%",
        "\\sbox0{%",
        f"\\begin{{tabular}}{{{_column_format(alignments)}}}",
        "\\toprule",
        " & ".join(_render_header(col) for col in df.columns) + " \\\\",
        "\\midrule",
    ]

    for idx, row in df.iterrows():
        if idx == marker:
            omitted = original_rows - max_rows
            lines.append("\\midrule")
            lines.append(
                f"\\multicolumn{{{len(df.columns)}}}{{c}}"
                f"{{\\textit{{... {omitted} rows omitted ...}}}} \\\\"
            )
            lines.append("\\midrule")
            continue
        # Zebra striping via the theme color `lightgray` (redefined under
        # dark_mode.tex), so the stripe stays legible in BOTH modes.
        if idx % 2 == 1:
            lines.append("\\rowcolor{lightgray}")
        lines.append(
            " & ".join(_render_cell(row[col], amounts[col]) for col in df.columns)
            + " \\\\"
        )

    lines += [
        "\\bottomrule",
        "\\end{tabular}%",
        # For check-overflow: how small the letters are after the shrinking.
        "}\\typeout{scitex-table \\csname f@size\\endcsname pt \\the\\wd0 \\space in "
        f"\\the\\linewidth\\space \\detokenize{{{base_name}}}}}\\box0",
        "}",
        "\\captionsetup{width=\\textwidth}",
    ]

    note = (
        f"\\textit{{Note: Table truncated to {max_rows} rows from "
        f"{original_rows} total rows for display purposes.}}"
    )
    if caption:
        block = caption.rstrip()
        if truncated:
            block = block.rstrip("}") + f" {note}" + "}"
        lines.append(block)
    else:
        lines.append(f"\\caption{{\\textbf{{Table {table_number}: {table_clean_name}}}")
        lines.append("\\\\")
        lines.append(note if truncated else "Data table generated from CSV file.")
        lines.append("}")

    # Label ONLY when the caption does not already carry one (no duplicates).
    if not (caption and "\\label{tab:" in caption):
        lines.append(f"\\label{{{label or 'tab:' + base_name}}}")

    lines.append("\\end{table}")
    return "\n".join(lines)


__all__ = [
    "MAX_ROWS",
    "caption_title",
    "escape_latex",
    "group_thousands",
    "is_amount_column",
    "is_number_column",
    "is_verbatim",
    "protect_verbatim",
    "read_table",
    "render_csv_table",
    "split_table_name",
]

# EOF
