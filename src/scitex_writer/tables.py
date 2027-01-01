#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: 2026-01-27
# File: src/scitex_writer/tables.py

"""Table management functions.

Usage::

    import scitex_writer as sw

    # List tables in project
    result = sw.tables.list("./my-paper")

    # Add a table
    sw.tables.add("./my-paper", "results", "col1,col2\\n1,2", "Results summary")

    # Convert CSV to LaTeX
    result = sw.tables.csv_to_latex("data.csv", "table.tex")

    # Run the whole engine pipeline (CSV/XLSX -> compiled LaTeX -> FINAL.tex)
    result = sw.tables.render("./my-paper", doc_type="manuscript")
"""

import shutil as _shutil
from typing import Literal as _Literal
from typing import Optional as _Optional

from ._mcp.handlers import csv_to_latex as _csv_to_latex
from ._mcp.handlers import latex_to_csv as _latex_to_csv
from ._mcp.handlers._tables_pipeline import process as _process
from ._mcp.utils import resolve_project_path as _resolve_project_path
from ._utils._added_media import copy_is_refused as _copy_is_refused
from ._utils._added_media import differs_from as _differs_from
from ._utils._added_media import link_target as _link_target
from ._utils._gone_links import ENDINGS as _ENDINGS
from ._utils._gone_links import TABLES as _TABLES
from ._utils._gone_links import gone_links as _gone_links
from ._utils._gone_links import problem as _problem
from ._utils._saving import float_version as _float_version
from ._utils._saving import refused as _refused
from ._utils._saving import save_float as _save_float
from ._utils._workspace_files import WorkspaceFiles as _WorkspaceFiles

try:
    from scitex_dev.decorators import supports_return_as as _supports_return_as
except ImportError:

    def _supports_return_as(fn):
        return fn


@_supports_return_as
def list(
    project_dir: str,
    doc_type: _Literal["manuscript", "supplementary", "revision"] = "manuscript",
) -> dict:
    """List all tables in a writer project.

    Args:
        project_dir: Path to scitex-writer project.
        doc_type: Document type to search.

    Returns:
        Dict with tables list and count. The ``version`` of a table is what
        ``add`` takes to replace it safely. ``problem`` is there when the
        table is a link and its file is gone or cannot be read; ``version``
        is None then.
    """
    try:
        project_path = _resolve_project_path(project_dir)
        doc_dirs = {
            "manuscript": project_path / "01_manuscript",
            "supplementary": project_path / "02_supplementary",
            "revision": project_path / "03_revision",
        }
        doc_dir = doc_dirs.get(doc_type)
        if not doc_dir or not doc_dir.exists():
            return {
                "success": False,
                "error": f"Document directory not found: {doc_type}",
            }

        table_dir = doc_dir / "contents" / "tables" / "caption_and_media"
        if not table_dir.exists():
            return {"success": True, "tables": [], "count": 0}

        problems = {}
        for link in _gone_links(table_dir, _ENDINGS[_TABLES]):
            problems.setdefault(link.stem, []).append(
                _problem(link, _TABLES, project_path)
            )

        tables = []
        # A link whose file is gone is a table, too, whatever its ending.
        found = {p.with_suffix(".csv") for p in table_dir.glob("*.csv")}
        found |= {table_dir / f"{stem}.csv" for stem in problems}
        for csv_file in sorted(found):
            caption_file = csv_file.with_suffix(".tex")
            tables.append(
                {
                    "name": csv_file.stem,
                    "csv_path": str(csv_file),
                    "caption_path": str(caption_file)
                    if caption_file.exists()
                    else None,
                    "has_caption": caption_file.exists(),
                    "version": None
                    if csv_file.stem in problems
                    else _float_version(table_dir, [caption_file.name, csv_file.name]),
                    **(
                        {"problem": "; ".join(problems[csv_file.stem])}
                        if csv_file.stem in problems
                        else {}
                    ),
                }
            )

        return {"success": True, "tables": tables, "count": len(tables)}
    except Exception as e:
        return {"success": False, "error": str(e)}


@_supports_return_as
def add(
    project_dir: str,
    name: str,
    csv_content: str,
    caption: str,
    label: _Optional[str] = None,
    doc_type: _Literal["manuscript", "supplementary"] = "manuscript",
    version: _Optional[str] = None,
    source: _Optional[str] = None,
) -> dict:
    """Add a new table (CSV + caption) to the project.

    Args:
        project_dir: Path to scitex-writer project.
        name: Table name (without extension).
        csv_content: CSV content as string.
        caption: Table caption text.
        label: LaTeX label (default: tab:<name>).
        doc_type: Target document type.
        version: The version of the table (from ``list`` or the last ``add``)
            this is based on: refused when it changed since. Without it, or
            with "none", a taken name is refused and nothing is replaced.
        source: The file csv_content was read from. One in the project's
            scripts/ is linked instead of copied, when csv_content is its text.

    Returns:
        Dict with csv_path, caption_path, label, version, replaced,
        ``linked_to`` when the file is linked and not copied, and
        ``warning`` when csv_content is not the text of ``source``, or when
        the author's own rule will refuse the copy.
    """
    try:
        project_path = _resolve_project_path(project_dir)
        doc_dirs = {
            "manuscript": project_path / "01_manuscript",
            "supplementary": project_path / "02_supplementary",
        }
        doc_dir = doc_dirs.get(doc_type)
        if not doc_dir:
            return {"success": False, "error": f"Invalid doc_type: {doc_type}"}

        table_dir = doc_dir / "contents" / "tables" / "caption_and_media"
        table_dir.mkdir(parents=True, exist_ok=True)

        csv_path = table_dir / f"{name}.csv"
        link_to = _link_target(source, project_path)
        warnings = []
        if link_to and _differs_from(link_to, csv_content):
            link_to = None
            warnings.append(
                f"csv_content differs from {source}, so it was written as a copy "
                "and not linked: a new version of that file will not reach the table."
            )

        if label is None:
            label = f"tab:{name.replace(' ', '_')}"
        caption_content = f"\\caption{{{caption}}}\n\\label{{{label}}}\n"
        caption_path = table_dir / f"{name}.tex"
        saved = _save_float(
            table_dir,
            caption_path.name,
            caption_content,
            csv_path.name,
            csv_content.encode("utf-8"),
            version,
            link_to,
        )
        if not link_to:
            warnings += filter(None, [_copy_is_refused(project_path)])

        return {
            "success": True,
            "csv_path": str(csv_path),
            "caption_path": str(caption_path),
            "label": label,
            **saved,
            **({"linked_to": str(link_to)} if link_to else {}),
            **({"warning": " ".join(warnings)} if warnings else {}),
        }
    except Exception as e:
        return _refused(e)


@_supports_return_as
def remove(
    project_dir: str,
    name: str,
    doc_type: _Literal["manuscript", "supplementary"] = "manuscript",
) -> dict:
    """Remove a table (CSV + caption) from the project.

    Args:
        project_dir: Path to scitex-writer project.
        name: Table name (without extension).
        doc_type: Document type.

    Returns:
        Dict with removed file paths.
    """
    try:
        project_path = _resolve_project_path(project_dir)
        doc_dirs = {
            "manuscript": project_path / "01_manuscript",
            "supplementary": project_path / "02_supplementary",
        }
        doc_dir = doc_dirs.get(doc_type)
        if not doc_dir:
            return {"success": False, "error": f"Invalid doc_type: {doc_type}"}

        table_dir = doc_dir / "contents" / "tables" / "caption_and_media"
        csv_path = table_dir / f"{name}.csv"
        caption_path = table_dir / f"{name}.tex"

        files = _WorkspaceFiles(project_path)
        with files.draft_lock(table_dir.relative_to(project_path)):
            removed = []
            if csv_path.exists() or csv_path.is_symlink():
                csv_path.unlink()
                removed.append(str(csv_path))
            if caption_path.exists() or caption_path.is_symlink():
                caption_path.unlink()
                removed.append(str(caption_path))

        if not removed:
            return {"success": False, "error": f"Table not found: {name}"}

        return {"success": True, "removed": removed}
    except Exception as e:
        return {"success": False, "error": str(e)}


@_supports_return_as
def archive(
    project_dir: str,
    name: str,
    doc_type: _Literal["manuscript", "supplementary"] = "manuscript",
) -> dict:
    """Move a table to legacy/ instead of deleting.

    Moves CSV and caption files from caption_and_media/ to legacy/,
    preserving them for potential reuse or supplementary materials.

    Args:
        project_dir: Path to scitex-writer project.
        name: Table name (without extension).
        doc_type: Document type.

    Returns:
        Dict with archived file paths.
    """
    try:
        project_path = _resolve_project_path(project_dir)
        doc_dirs = {
            "manuscript": project_path / "01_manuscript",
            "supplementary": project_path / "02_supplementary",
        }
        doc_dir = doc_dirs.get(doc_type)
        if not doc_dir:
            return {"success": False, "error": f"Invalid doc_type: {doc_type}"}

        table_dir = doc_dir / "contents" / "tables" / "caption_and_media"
        legacy_dir = doc_dir / "contents" / "tables" / "legacy"
        files = _WorkspaceFiles(project_path)
        with files.draft_lock(table_dir.relative_to(project_path)):
            legacy_dir.mkdir(parents=True, exist_ok=True)

            archived = []
            for ext in [".csv", ".tex"]:
                src = table_dir / f"{name}{ext}"
                if src.exists() or src.is_symlink():
                    dest = legacy_dir / src.name
                    _shutil.move(str(src), str(dest))
                    archived.append({"from": str(src), "to": str(dest)})

        if not archived:
            return {"success": False, "error": f"Table not found: {name}"}

        return {"success": True, "archived": archived}
    except Exception as e:
        return {"success": False, "error": str(e)}


@_supports_return_as
def csv_to_latex(
    csv_path: str,
    output_path: _Optional[str] = None,
    caption: _Optional[str] = None,
    label: _Optional[str] = None,
    longtable: bool = False,
) -> dict:
    """Convert CSV file to LaTeX table format.

    Args:
        csv_path: Path to CSV file.
        output_path: Output .tex file path (optional).
        caption: Table caption.
        label: LaTeX label.
        longtable: Use longtable environment.

    Returns:
        Dict with latex_content and output_path.
    """
    return _csv_to_latex(csv_path, output_path, caption, label, longtable)


@_supports_return_as
def latex_to_csv(
    latex_path: str,
    output_path: _Optional[str] = None,
    table_index: int = 0,
) -> dict:
    """Convert LaTeX table to CSV format.

    Args:
        latex_path: Path to LaTeX file.
        output_path: Output .csv file path (optional).
        table_index: Which table to extract (0-indexed).

    Returns:
        Dict with preview and output_path.
    """
    return _latex_to_csv(latex_path, output_path, table_index)


@_supports_return_as
def render(
    project_dir: str,
    doc_type: _Literal["manuscript", "supplementary", "revision"] = "manuscript",
    no_tables: bool = False,
) -> dict:
    """Run the engine's table pipeline for ``doc_type``.

    The pure-Python port of ``scripts/shell/modules/process_tables.sh``: refreshes
    CSVs from newer Excel sources, writes a default caption for any table lacking
    one, renders every ``NN_*.csv`` to LaTeX through the single pandas backend
    (whole-cell verbatim passthrough for ``$``/``\\`` cells), and gathers the
    results into the compiled ``FINAL.tex``. With no tables at all it emits a
    comment-only fallback header -- never a placeholder float.

    ``no_tables=True`` skips everything (the shell's ``--no_tables``). Returns
    ``{success, tables_compiled, captions_created, xlsx_converted, tables,
    compiled_file, fallback_header, skipped, error}``.
    """
    return _process(project_dir, doc_type, no_tables)


__all__ = [
    "list",
    "add",
    "remove",
    "archive",
    "csv_to_latex",
    "latex_to_csv",
    "render",
]

# EOF
