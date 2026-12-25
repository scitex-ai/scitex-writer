#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/_overleaf_import.py

"""Import logic: Overleaf ZIP -> scitex-writer project."""

import shutil
import tempfile
from pathlib import Path
from typing import Callable, Optional

from ._paper import Paper, read_paper
from ._parsing import find_style_files
from ._zip_files import MAX_ZIP_BYTES, ZipRefused, unpack


def read_overleaf_zip(source, folder) -> Paper:
    """The paper in the ZIP ``source``, unpacked below the empty ``folder``.

    ``source`` is a path or an open file. Raises :class:`ZipRefused`.
    """
    return read_paper(unpack(source, folder))


def from_overleaf(
    zip_path: str,
    output_dir: Optional[str] = None,
    project_name: Optional[str] = None,
    dry_run: bool = False,
    force: bool = False,
    clone_fn: Optional[Callable[..., bool]] = None,
) -> dict:
    """Import an Overleaf ZIP export into a new scitex-writer project.

    Parameters
    ----------
    zip_path : str
        Path to the Overleaf ZIP file.
    output_dir : str, optional
        Directory to create the project in. Defaults to ./<project_name>.
    project_name : str, optional
        Name for the new project. Derived from ZIP filename if omitted.
    dry_run : bool
        If True, analyze and report mapping without creating files.
    force : bool
        If True, overwrite output_dir if it already exists.
    clone_fn : callable, optional
        Function used to materialize the scitex-writer template skeleton at
        the output directory. Signature ``(project_dir: str, *,
        git_strategy: str) -> bool``. Defaults to
        :func:`scitex_writer._project._create.clone_writer_project` (which
        clones the template repo over the network). Tests inject a local
        skeleton-creator so the import runs fully offline.
    """
    try:
        zip_obj = Path(zip_path).resolve()
        if not zip_obj.exists():
            return {"success": False, "error": f"ZIP file not found: {zip_path}"}
        if zip_obj.stat().st_size > MAX_ZIP_BYTES:
            raise ZipRefused("zip_too_large", limit=MAX_ZIP_BYTES // (1024 * 1024))

        if not project_name:
            project_name = zip_obj.stem
        out_path = (
            Path(output_dir).resolve() if output_dir else Path.cwd() / project_name
        )

        if out_path.exists() and not force:
            return {
                "success": False,
                "error": f"Output directory already exists: {out_path}\nUse --force to overwrite.",
            }

        with tempfile.TemporaryDirectory(prefix="scitex_overleaf_import_") as tmp:
            try:
                paper = read_overleaf_zip(zip_obj, Path(tmp))
            except ZipRefused as refusal:
                if refusal.code == "zip_broken":
                    return {
                        "success": False,
                        "error": f"Not a valid ZIP file: {zip_path}",
                    }
                raise
            report = _build_report(paper, Path(tmp))
            notes = [str(note) for note in paper.notes]
            if dry_run:
                return {
                    "success": True,
                    "dry_run": True,
                    "project_path": str(out_path),
                    "mapping_report": report,
                    "warnings": notes,
                    "message": f"Dry run: would create project at {out_path}",
                }
            _create_project(out_path, force, paper, clone_fn)
        return {
            "success": True,
            "dry_run": False,
            "project_path": str(out_path),
            "mapping_report": report,
            "warnings": notes,
            "message": (
                f"Imported {zip_obj.name} into {out_path}. "
                f"Mapped {len(report['sections'])} section(s), "
                f"{len(report['bib_files'])} bib, {len(report['images'])} image(s), "
                f"{len(report['tables'])} table(s)."
            ),
        }

    except Exception as e:
        return {"success": False, "error": str(e)}


def _build_report(paper: Paper, unpacked: Path) -> dict:
    """What of the paper goes where."""
    sections = {"abstract": ["Abstract"]} if paper.abstract else {}
    data = [name for name in paper.files if name.lower().endswith((".csv", ".tsv"))]
    return {
        "main_tex": paper.main,
        "sections": sections | paper.sections.headings,
        "metadata": {
            "title": paper.title or None,
            "authors_found": bool(paper.authors.names),
            "keywords_found": bool(paper.keywords),
        },
        "bib_files": list(paper.bibliographies),
        "images": [name for name in paper.files if name not in data],
        "tables": data,
        "custom_styles": [f.name for f in find_style_files(unpacked)],
    }


def _create_project(
    out_path: Path,
    force: bool,
    paper: Paper,
    clone_fn: Optional[Callable[..., bool]],
) -> None:
    """A new project from the template, with the paper in it."""
    from .._utils._workspace_files import WorkspaceFiles
    from ._into_project import ARCHIVE, bring_in

    if clone_fn is None:
        from .._project._create import clone_writer_project

        clone_fn = clone_writer_project
    if out_path.exists() and force:
        shutil.rmtree(out_path)
    if not clone_fn(str(out_path), git_strategy="none"):
        raise RuntimeError(f"Failed to clone scitex-writer template to {out_path}")
    _plan, kept = bring_in(WorkspaceFiles(out_path), paper)
    # Only the text of the template was replaced: nobody wrote it.
    shutil.rmtree(out_path / kept, ignore_errors=True)
    archive = out_path / ARCHIVE
    if archive.is_dir() and not any(archive.iterdir()):
        archive.rmdir()


# EOF
