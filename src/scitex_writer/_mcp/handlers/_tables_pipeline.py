#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_tables_pipeline.py

r"""The table pipeline: a pure-Python port of ``process_tables.sh``.

Ports the shell module (plus its sourced ``03_csv2tex.src`` / ``04_gather.src``)
stage for stage, reading the SAME config keys the shell read via ``yq``:
``tables.dir``, ``tables.caption_media_dir``, ``tables.compiled_dir`` and
``tables.compiled_file`` from ``config/config_<doc_type>.yaml``.

Stages (``process`` runs them in order):

1. ``init_tables``       -- clear ``compiled_dir/*.tex``, create the table dirs,
                            truncate the gathered ``FINAL.tex``.
2. ``xlsx2csv_convert``  -- refresh ``NN_*.csv`` from a newer ``NN_*.xlsx/.xls``.
3. ``ensure_caption``    -- write a default ``NN_*.tex`` caption where none exists.
4. ``csv2tex``           -- render each ``NN_*.csv`` through the ONE pandas
                            backend (:mod:`scitex_writer._utils._csv_table`).
5. ``gather_table_tex_files`` -- assemble ``FINAL.tex`` (+ ``_placeable/`` copies).

Two behaviours the shell pinned and this port keeps:

* the NO-tables fallback header emits **no table float** -- only LaTeX comments
  (card writer-stray-table-zero-artifact: a placeholder float rendered as a
  stray counter-numbered "Table 0" with a spurious ``tab:0_Tables_Header``
  label);
* an end-block ``\input`` is GUARDED by ``\ifcsname scitextabplaced@<n>``, so a
  table placed inline with ``\scitextab{<n>}`` is not also duplicated at the end.

Robust by construction: pathlib only (never shells out to find/rm/mv); every
write target is resolved and asserted to live INSIDE the project root; fail-loud
(explicit error dict + actionable hint) on a missing project dir / config.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from datetime import datetime, time
from pathlib import Path
from typing import Optional

from ..._compile._unwritten import example_tables
from ..._dataclasses import TablesResult
from ..._utils._csv_table import MAX_ROWS, render_csv_table
from ..._utils._same_number import same_number_warnings
from ..._utils._tex_paths import tex_path
from ..._utils._unwritten_caption import without_placeholder
from ...rounding import rounded_in
from ..._utils._gone_links import TABLES, refuse_gone_links
from ..utils import resolve_project_path

DOC_DIRS = {
    "manuscript": "01_manuscript",
    "supplementary": "02_supplementary",
    "revision": "03_revision",
}

_CFG_KEYS = {
    "table_dir": ("tables", "dir"),
    "caption_media_dir": ("tables", "caption_media_dir"),
    "compiled_dir": ("tables", "compiled_dir"),
    "compiled_file": ("tables", "compiled_file"),
}

HEADER_NAME = "00_Tables_Header.tex"

# Comment-only fallback: NO renderable float, caption or label (see module doc).
FALLBACK_HEADER = r"""%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%% TABLES
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%% No tables are present in this manuscript.
%% The "Tables" \section*, \label{tables} and \pdfbookmark are emitted once by
%% base.tex (single source of truth). This fallback header deliberately emits
%% NO table float, caption or label, so an empty-tables manuscript never shows
%% a stray placeholder "Table" (previously \label{tab:0_Tables_Header}).
%%
%% To add a table: place a CSV in caption_and_media/ named XX_description.csv,
%% add a matching caption XX_description.tex, then reference it in the body as
%% Table~\ref{tab:XX_description}.
"""


def _default_caption(rel_path: str) -> str:
    """The placeholder caption written for a CSV that has none (shell parity)."""
    return (
        f"%% Edit this file: {rel_path}\n"
        "\\caption{\\textbf{TABLE TITLE HERE}\\\\\n"
        "\\smallskip\n"
        f"TABLE CAPTION HERE. Edit this caption at \\url{{{rel_path}}}.\n"
        "}\n"
    )


def _cfg_get(cfg: dict, path, default=None):
    """Nested dict lookup by a key-tuple; ``default`` if any level is absent."""
    cur = cfg
    for key in path:
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


def _resolve(project_path: Path, rel) -> Optional[Path]:
    """Resolve a config path (possibly ``./``-relative) against the project root."""
    if not rel:
        return None
    rel = str(rel)
    if rel.startswith("./"):
        rel = rel[2:]
    return (project_path / rel).resolve()


def _within(boundary: Path, target: Path) -> bool:
    """True iff ``target`` resolves to a path inside ``boundary`` (guard ``..``)."""
    try:
        target.resolve().relative_to(boundary)
        return True
    except ValueError:
        return False


def _numbered(directory: Path, suffix: str):
    """Sorted ``NN*<suffix>`` entries of ``directory`` (the shell's ``[0-9]*`` glob)."""
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.glob(f"[0-9]*{suffix}") if p.is_file())


def init_tables(
    table_dir: Path, caption_media_dir: Path, compiled_dir: Path, compiled_file: Path
) -> None:
    """Stage 1: clear stale compiled tables and (re)create the table directories."""
    if compiled_dir.is_dir():
        for stale in compiled_dir.glob("*.tex"):
            stale.unlink()
    for directory in (table_dir, caption_media_dir, compiled_dir):
        directory.mkdir(parents=True, exist_ok=True)
    compiled_file.parent.mkdir(parents=True, exist_ok=True)
    compiled_file.write_text("\n", encoding="utf-8")


def _as_excel_shows(column: list) -> list:
    """Numbers with the 15 digits Excel has, and dates without a time of 0:00."""
    times = [cell for cell in column if isinstance(cell, datetime)]
    only_days = all(cell.time() == time(0) for cell in times)

    def shown(cell):
        if isinstance(cell, float):
            return f"{cell:.15g}"  # 0.3, not 0.30000000000000004
        if only_days and isinstance(cell, datetime):
            return cell.date()
        return cell

    return [shown(cell) for cell in column]


#: ``0.00`` and ``#,##0.00``: a number with a fixed count of decimal places.
_FIXED_PLACES = re.compile(r"(?:#,##)?0\.(0+)")


def _with_shown_zeros(xlsx_file: Path, sheet) -> None:
    """A cell Excel shows as 0.40 is stored as 0.4: put the zeros back.

    Zeros are added only; a number with more digits than Excel shows keeps them.
    """
    if xlsx_file.suffix.lower() != ".xlsx":
        return
    try:
        from openpyxl import load_workbook
    except ImportError:
        return  # another reader read the sheet; its numbers stay as stored

    book = load_workbook(xlsx_file, data_only=True)
    try:
        rows = book.worksheets[0].iter_rows(min_row=2, max_col=sheet.shape[1])
        for at, cells in zip(range(sheet.shape[0]), rows):
            for col, cell in enumerate(cells):
                found = _FIXED_PLACES.fullmatch(str(cell.number_format))
                number = cell.value
                if not found or isinstance(number, bool):
                    continue
                if not isinstance(number, (int, float)):
                    continue
                written = f"{number:.15g}"
                if "e" in written or written != str(sheet.iat[at, col]):
                    continue  # not the row or the form this knows
                whole, _, places = written.partition(".")
                missing = len(found[1]) - len(places)
                if missing > 0:
                    sheet.iat[at, col] = f"{whole}.{places}{'0' * missing}"
    finally:
        book.close()


def _cannot_read(excel: Path, why: Exception) -> RuntimeError:
    """Which Excel table stops the compile, and what to install for it."""
    reader = re.search(r"dependency '([\w-]+)'|Import ([\w-]+)`", str(why))
    if isinstance(why, ImportError) and reader:
        name = reader[1] or reader[2]
        said = f"{name} is not installed. Run: pip install {name}"
    else:
        said = str(why)
    return RuntimeError(f"Excel table {'/'.join(excel.parts[-5:])} cannot be read: {said}")


def xlsx_to_csv(xlsx_file: Path, csv_file: Path) -> None:
    """Convert one Excel file to CSV: pandas first, else the ``xlsx2csv`` binary.

    Raises an error that names the file when neither route works -- a table
    silently missing from the PDF is worse than a loud failure.
    """
    try:
        import pandas as pd

        # As objects: 5 stays 5 beside an empty cell, not 5.0.
        sheet = pd.read_excel(xlsx_file, dtype=object, keep_default_na=False)
        for at in range(sheet.shape[1]):
            column = pd.Series(_as_excel_shows(list(sheet.iloc[:, at])), dtype=object)
            sheet.isetitem(at, column)
        _with_shown_zeros(xlsx_file, sheet)
        sheet.to_csv(csv_file, index=False)
        return
    except Exception as why:
        binary = shutil.which("xlsx2csv")
        command = [binary, str(xlsx_file), str(csv_file)]
        if binary is None or subprocess.run(command, capture_output=True).returncode:
            raise _cannot_read(xlsx_file, why) from why


def xlsx2csv_convert(caption_media_dir: Path) -> int:
    """Stage 2: refresh each ``NN_*.csv`` whose Excel source is newer (or absent).

    Returns the number of files converted.
    """
    converted = 0
    excels = _numbered(caption_media_dir, ".xlsx") + _numbered(
        caption_media_dir, ".xls"
    )
    for xlsx_file in sorted(excels):
        csv_file = xlsx_file.with_suffix(".csv")
        if csv_file.exists() and csv_file.stat().st_mtime >= xlsx_file.stat().st_mtime:
            continue
        xlsx_to_csv(xlsx_file, csv_file)
        converted += 1
    return converted


def ensure_caption(caption_media_dir: Path, project_path: Path) -> int:
    """Stage 3: write a default caption for every CSV lacking one.

    A symlinked caption counts as present (the shell tested ``-f || -L``).
    Returns the number of caption files created.
    """
    created = 0
    for csv_file in _numbered(caption_media_dir, ".csv"):
        caption_file = csv_file.with_suffix(".tex")
        if caption_file.exists() or caption_file.is_symlink():
            continue
        try:
            rel_path = str(caption_file.resolve().relative_to(project_path))
        except ValueError:
            rel_path = caption_file.name
        try:
            with caption_file.open("x", encoding="utf-8") as stream:
                stream.write(_default_caption(rel_path))
        except FileExistsError:  # somebody wrote one just now
            continue
        created += 1
    return created


def csv2tex(
    caption_media_dir: Path, compiled_dir: Path, max_rows: int = MAX_ROWS
) -> list:
    """Stage 4: render every ``NN_*.csv`` to ``compiled_dir/NN_*.tex``.

    ONE backend (pandas) -- see :mod:`scitex_writer._utils._csv_table` for why the
    shell's 4-way backend selection is gone. The template's example tables are
    left out while nobody touched them. Returns one dict per table.
    """
    rendered = []
    examples = example_tables(caption_media_dir)
    for csv_file in _numbered(caption_media_dir, ".csv"):
        if csv_file.stem in examples:
            # \\scitextab finds an empty file for it.
            number = csv_file.stem.split("_", 1)[0]
            placeable = compiled_dir / "_placeable" / f"{number}.tex"
            placeable.parent.mkdir(exist_ok=True)
            placeable.write_text(f"% {csv_file.stem} is an example\n", encoding="utf-8")
            continue
        caption_file = csv_file.with_suffix(".tex")
        has_caption = caption_file.exists() or caption_file.is_symlink()
        caption = (
            without_placeholder(caption_file.read_text(encoding="utf-8")).strip()
            if has_caption
            else None
        )
        compiled_file = compiled_dir / f"{csv_file.stem}.tex"
        latex = render_csv_table(csv_file, caption=caption, max_rows=max_rows)
        compiled_file.write_text(latex + "\n", encoding="utf-8")

        import pandas as pd

        frame = pd.read_csv(csv_file)
        rendered.append(
            {
                "name": csv_file.stem,
                "csv": str(csv_file),
                "tex": str(compiled_file),
                "rows": int(len(frame)),
                "columns": int(len(frame.columns)),
                "truncated": bool(len(frame) > max_rows),
                "caption_generated": not has_caption,
            }
        )
    return rendered


def rounded_before(caption_media_dir: Path, compiled_dir: Path) -> list:
    """Say which tables of the last compile showed rounded numbers.

    Writers up to 2.63.0 cut them to three decimal places. Called before the old
    tables are cleared, so an author hears it once.
    """
    remarks = []
    for csv_file in _numbered(caption_media_dir, ".csv"):
        old = compiled_dir / f"{csv_file.stem}.tex"
        if not old.is_file():
            continue
        found = rounded_in(
            csv_file.read_text(encoding="utf-8", errors="replace"),
            old.read_text(encoding="utf-8", errors="replace"),
        )
        if found:
            remarks.append(
                f"{csv_file.stem}: {len(found)} number(s) are now printed as the CSV "
                f"has them. The last PDF showed them rounded ({found[0]['written']} as "
                f"{found[0]['printed']}). All of them: "
                "scitex-writer check-printed-numbers"
            )
    return remarks


def gather_table_tex_files(
    compiled_dir: Path, compiled_file: Path, tex_root: Optional[Path] = None
) -> dict:
    """Stage 5: assemble ``FINAL.tex`` from the compiled tables.

    With NO real table, writes the comment-only ``00_Tables_Header.tex`` fallback
    (no float -- card writer-stray-table-zero-artifact) and inputs it. With real
    tables, copies each into ``_placeable/<number>.tex`` (so the author may place
    it inline with ``\\scitextab{<number>}``) and emits a GUARDED end-block
    ``\\input`` so an inline-placed table is not duplicated.

    ``tex_root`` is the project root: each ``\\input`` names its file relative
    to it (:func:`scitex_writer._utils._tex_paths.tex_path`; ``None`` keeps the
    path as given), so the flattened manuscript never carries the checkout's
    absolute path.

    Tables with the same number are printed together by ``\\scitextab``: each
    would otherwise replace the one before. ``warnings`` names them.

    Returns ``{"table_count": int, "fallback_header": bool, "warnings": list}``.
    """
    real_tables = [p for p in _numbered(compiled_dir, ".tex") if p.name != HEADER_NAME]
    has_real_tables = bool(real_tables)

    lines = [
        "% Auto-generated file containing all table inputs",
        "% Generated by gather_table_tex_files()",
        "",
    ]

    if not has_real_tables:
        header_file = compiled_dir / HEADER_NAME
        header_file.write_text(FALLBACK_HEADER, encoding="utf-8")
        lines.append(f"\\input{{{tex_path(header_file, tex_root)}}}")
        lines.append("")
        compiled_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {"table_count": 0, "fallback_header": True, "warnings": []}

    placeable_dir = compiled_dir / "_placeable"
    placeable_dir.mkdir(parents=True, exist_ok=True)
    by_number: dict = {}
    for table_tex in real_tables:
        number = table_tex.stem.split("_", 1)[0]
        by_number.setdefault(number, []).append(table_tex)
        (placeable_dir / f"{number}.tex").write_text(
            "\n".join(t.read_text(encoding="utf-8") for t in by_number[number]),
            encoding="utf-8",
        )
        lines.append(f"% Table from: {table_tex.name}")
        lines.append(
            f"\\ifcsname scitextabplaced@{number}\\endcsname"
            "\\else\\csname scitexendtables\\endcsname"
            f"\\input{{{tex_path(table_tex, tex_root)}}}\\fi"
        )
        lines.append("")
    compiled_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "table_count": len(real_tables),
        "fallback_header": False,
        "warnings": same_number_warnings(
            "tables",
            "scitextab",
            {n: [t.stem for t in found] for n, found in by_number.items()},
        ),
    }


def process(
    project_dir: str,
    doc_type: str = "manuscript",
    no_tables: bool = False,
    max_rows: int = MAX_ROWS,
) -> dict:
    """Run the whole table pipeline for ``doc_type`` and return its outcome.

    Parameters
    ----------
    project_dir : str
        Path to the scitex-writer project directory.
    doc_type : str
        One of 'manuscript' (default), 'supplementary', 'revision'.
    no_tables : bool
        Skip all table processing (the shell's ``--no_tables`` early exit).
    max_rows : int
        Data rows shown per table before truncation.

    Returns
    -------
    dict
        The serialized :class:`TablesResult`. On failure ``error`` carries an
        actionable hint (fail-loud, never a silent no-op).
    """
    try:
        if no_tables:
            return TablesResult(success=True, skipped=True).to_dict()

        if doc_type not in DOC_DIRS:
            return {
                "success": False,
                "error": (
                    f"Invalid doc_type '{doc_type}'. Must be one of: {tuple(DOC_DIRS)}"
                ),
            }

        project_path = resolve_project_path(project_dir)
        if not project_path.is_dir():
            return {
                "success": False,
                "error": (
                    f"Project directory not found: {project_path}. "
                    f"Check the path passed as project_dir."
                ),
            }

        config_path = project_path / "config" / f"config_{doc_type}.yaml"
        if not config_path.exists():
            return {
                "success": False,
                "error": (
                    f"Config not found: {config_path}. "
                    f"Run `scitex-writer update-project` or check --doc-type."
                ),
            }
        try:
            import yaml
        except ImportError:
            return {
                "success": False,
                "error": "PyYAML not installed. Fix: pip install pyyaml",
            }
        try:
            cfg = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as e:
            return {"success": False, "error": f"{config_path} is not valid YAML: {e}"}

        paths = {}
        for name, key in _CFG_KEYS.items():
            resolved = _resolve(project_path, _cfg_get(cfg, key))
            if resolved is None:
                return {
                    "success": False,
                    "error": (
                        f"{'.'.join(key)} is missing in {config_path}; "
                        f"cannot resolve the table {name.replace('_', ' ')}."
                    ),
                }
            paths[name] = resolved

        boundary = project_path.resolve()
        if not all(_within(boundary, p) for p in paths.values()):
            return {
                "success": False,
                "error": (
                    "Refusing to run: a tables.* path resolves OUTSIDE the "
                    f"project root {boundary} (config path escape via '..'?)."
                ),
            }

        refuse_gone_links(paths["caption_media_dir"], TABLES, boundary)
        rounded = rounded_before(paths["caption_media_dir"], paths["compiled_dir"])
        init_tables(
            paths["table_dir"],
            paths["caption_media_dir"],
            paths["compiled_dir"],
            paths["compiled_file"],
        )
        xlsx_converted = xlsx2csv_convert(paths["caption_media_dir"])
        captions_created = ensure_caption(paths["caption_media_dir"], boundary)
        tables = csv2tex(
            paths["caption_media_dir"], paths["compiled_dir"], max_rows=max_rows
        )
        gathered = gather_table_tex_files(
            paths["compiled_dir"], paths["compiled_file"], tex_root=boundary
        )

        result = TablesResult(
            success=True,
            tables_compiled=gathered["table_count"],
            captions_created=captions_created,
            xlsx_converted=xlsx_converted,
            tables=tables,
            compiled_file=str(paths["compiled_file"]),
            fallback_header=gathered["fallback_header"],
            warnings=rounded + gathered["warnings"],
        )
        result.validate()
        return result.to_dict()
    except Exception as e:
        return {"success": False, "error": str(e)}


__all__ = [
    "csv2tex",
    "ensure_caption",
    "gather_table_tex_files",
    "init_tables",
    "process",
    "xlsx2csv_convert",
    "xlsx_to_csv",
]

# EOF
