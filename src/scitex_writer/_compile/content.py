#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: 2026-02-08
# File: src/scitex_writer/_compile/content.py

"""Content/preview compilation for LaTeX snippets.

Compiles raw LaTeX content to PDF using the shell scripts layer:
  scripts/python/tex_snippet2full.py → builds .tex document
  scripts/shell/compile_content.sh → compiles to PDF via latexmk
"""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import BinaryIO, Literal, Optional

from .._dataclasses import CompilationResult
from .._utils._workspace_files import UNREADABLE, WorkspaceFiles
from ._confine import InputPathRefused, refuse_escaping_paths, tex_env
from ._missing_parts import missing_parts_result
from ._project_images import pictures, project_of, spellings
from ._turned_off import (
    compile_places,
    compiling_is_off,
    require_engine_allowed,
    says_turned_off,
    turned_off_result,
)

#: Exit code reported when a source names a path outside its directory.
EXIT_INPUT_REFUSED = 77

#: Project files holding generated macro definitions a section may use
#: (``\\vclaim``). Copied into the private compile directory, never read in
#: place, so the confined compile still names nothing outside it.
PROJECT_PREAMBLE_FILES = ("00_shared/claims_rendered.tex",)

#: Documents of a writer project; a section previews in its document's preamble.
DOCUMENT_DIRS = ("01_manuscript", "02_supplementary", "03_revision")


def section_document(section_path: str) -> str:
    """The document a project-relative section path belongs to.

    ``02_supplementary/contents/methods.tex`` -> ``02_supplementary``; anything
    outside a document directory previews in the manuscript's preamble.
    """
    head = Path(section_path).parts[:1]
    return head[0] if head and head[0] in DOCUMENT_DIRS else DOCUMENT_DIRS[0]


def preamble_source_files(project_dir: str, document: str) -> list[Path]:
    """Project files the preview preamble of ``document`` is built from.

    ``<document>/base.tex`` and the shared ``.tex`` it inputs (``00_shared``
    and its ``latex_styles``), sorted; for a cache key over that preamble.
    """
    root = Path(project_dir)
    files = [root / document / "base.tex"]
    for pattern in ("00_shared/*.tex", "00_shared/latex_styles/*.tex"):
        files.extend(sorted(root.glob(pattern)))
    return files


def _stage_project_preamble(project_dir: Optional[str], temp_dir: Path) -> list[Path]:
    """Copy the project's generated macro files into ``temp_dir``."""
    if not project_dir:
        return []
    files = WorkspaceFiles(project_dir)
    staged = []
    for index, relative in enumerate(PROJECT_PREAMBLE_FILES):
        try:
            text = files.read_text(relative, errors="replace", inside=files.workspace)
        except UNREADABLE:
            continue
        target = temp_dir / f"preamble_{index}_{Path(relative).name}"
        target.write_text(text, encoding="utf-8")
        staged.append(target)
    return staged


def project_pictures(text: str, project_dir: str) -> dict[str, str]:
    """The pictures ``text`` includes: path as LaTeX reads it -> its real place.

    A path starts at the writer folder or, like in a full compile, at the
    project's main folder. A picture that is in neither, or is not the
    project's, is left out: LaTeX then names the missing file.
    """
    files = WorkspaceFiles(project_dir)
    folders = [files.workspace]
    if project := project_of(files.workspace):
        folders.append(project)
    found = {}
    for picture in pictures(text):
        for folder, name in (
            (folder, name) for folder in folders for name in spellings(picture.name)
        ):
            if files.is_file(folder / name):
                found[Path(name).as_posix()] = str(folder / name)
                break
    return found


def _picture_digest(source: BinaryIO) -> str:
    digest = hashlib.sha256()
    for chunk in iter(lambda: source.read(1024 * 1024), b""):
        digest.update(chunk)
    return digest.hexdigest()


def project_picture_digests(text: str, project_dir: str) -> dict[str, str]:
    """Hash the workspace pictures referenced by a section preview."""
    files = WorkspaceFiles(project_dir)
    digests = {}
    for name, place in project_pictures(text, project_dir).items():
        with files.open(place) as source:
            digests[name] = _picture_digest(source)
    return digests


def _stage_project_pictures(
    text: str, project_dir: str, temp_dir: Path
) -> dict[str, Path]:
    """Copy the pictures ``text`` includes to the paths it names them by."""
    files = WorkspaceFiles(project_dir)
    staged = {}
    for name, place in project_pictures(text, project_dir).items():
        target = temp_dir / name
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            with files.open(place) as source, target.open("wb") as copy:
                shutil.copyfileobj(source, copy)
        staged[name] = target
    return staged


def _get_scripts_dir(project_dir: Optional[str] = None) -> Path:
    """Get the installed engine's scripts directory.

    The installed package's engine (:func:`scitex_writer.workspace_layout.
    package_scripts_dir`); a project's own ``scripts/`` is never used.
    ``project_dir`` is accepted for compatibility and ignored.
    """
    from ..workspace_layout import package_scripts_dir

    scripts = package_scripts_dir()
    if scripts is not None and (scripts / "shell").is_dir():
        return scripts
    raise FileNotFoundError("Cannot find scripts directory")


def compile_content(
    latex_content: str,
    project_dir: Optional[str] = None,
    color_mode: Literal["light", "dark"] = "light",
    name: str = "content",
    timeout: int = 60,
    keep_aux: bool = False,
    document: Optional[str] = None,
    latex_program: Literal["pdflatex", "xelatex"] = "pdflatex",
    *,
    figures: Mapping[str, bytes] | None = None,
    expected_project_pictures: Mapping[str, str] | None = None,
    preamble_dir: str | None = None,
) -> CompilationResult:
    """Compile raw LaTeX content to PDF.

    Creates a standalone document from the provided LaTeX content and compiles
    it to PDF. Supports light/dark color modes for comfortable viewing.

    Parameters
    ----------
    latex_content : str
        Raw LaTeX content. Can be a complete document (with \\documentclass)
        or body-only content (will be wrapped automatically).
    project_dir : str, optional
        Path to scitex-writer project. If provided, PDF is copied to
        the project's .preview/ directory, and body-only content is wrapped in
        the preamble a full compile of ``document`` uses (its ``base.tex`` up
        to ``\\begin{document}``, every ``\\input`` inlined from the
        project), so every writer macro (``\\noclaim``, ``\\clewval``,
        ``\\vclaim``, ...) is defined as in the PDF. A project without that
        preamble gets a minimal one with its generated claim macros
        (``00_shared/claims_rendered.tex``); writer macros still undefined
        render as placeholders instead of failing the compile.
    color_mode : str
        Color theme: 'light' (default) or 'dark' (Monaco #1E1E1E).
    name : str
        Output filename (without extension).
    timeout : int
        Compilation timeout in seconds.
    keep_aux : bool
        Keep auxiliary files after compilation.
    document : str, optional
        Document directory whose preamble wraps body-only content
        (``01_manuscript`` by default; see :func:`section_document`).
    latex_program : {"pdflatex", "xelatex"}
        Program selected by latexmk. Use xelatex with a Unicode preamble.
    figures : mapping of str to bytes, optional
        Image contents indexed by plain PNG, JPEG or PDF filenames. Use
        ``figures/<filename>`` as the path in the LaTeX source.
    expected_project_pictures : mapping of str to str, optional
        SHA-256 by picture path. If supplied, the staged project pictures
        must match this mapping before either engine can publish a PDF.

    Returns
    -------
    CompilationResult
        Unified compile-result dataclass. Always carries ``success``,
        ``exit_code``, ``stdout``, ``stderr``, ``output_pdf``,
        ``log_file``, ``color_mode``, ``temp_dir``, ``message`` —
        regardless of which code path (success / failure / timeout /
        internal exception) the call took.

        Migrated from the legacy ad-hoc dict return in 2026-06-10 (G1
        of the proj-scitex-hub triage, follow-up to G2 #124 atomic
        publish + G3 #125 flock serialization). Callers that previously
        did ``result["success"]`` now use ``result.success``;
        ``result.get("temp_dir")`` becomes ``result.temp_dir``; etc.
        The Django consumer can serialize the dataclass via
        ``dataclasses.asdict(result)`` if a dict-shaped JSON payload is
        still required on the wire.
    """
    if compiling_is_off():
        return turned_off_result(color_mode=color_mode)
    refused = missing_parts_result(latex_content, color_mode=color_mode)
    if refused is not None:
        return refused

    # Sanitize name: strip .tex extension if present
    if name.endswith(".tex"):
        name = name[:-4]

    temp_dir: Optional[Path] = None
    try:
        scripts_dir = _get_scripts_dir(project_dir)
        doc_builder = scripts_dir / "python" / "tex_snippet2full.py"
        compiler = scripts_dir / "shell" / "compile_content.sh"

        temp_dir = Path(tempfile.mkdtemp(prefix=f"scitex_content_{name}_"))
        body_file = temp_dir / "body.tex"
        tex_file = temp_dir / f"{name}.tex"
        pdf_file = temp_dir / f"{name}.pdf"
        log_path = temp_dir / f"{name}.log"

        # Write body content
        body_file.write_text(latex_content, encoding="utf-8")

        # The preview is self-contained: it runs in its private directory and
        # may name nothing outside it (see _confine).
        try:
            refuse_escaping_paths(
                temp_dir,
                root=temp_dir,
                texts={"content": latex_content},
                scan_tree=False,
            )
            if figures:
                figure_dir = temp_dir / "figures"
                figure_dir.mkdir()
                for filename, data in figures.items():
                    if not re.fullmatch(r"[A-Za-z0-9_-]+\.(?:png|jpe?g|pdf)", filename):
                        raise InputPathRefused(
                            [f"Invalid preview figure name: {filename!r}"]
                        )
                    (figure_dir / filename).write_bytes(data)
            staged = (
                _stage_project_pictures(latex_content, project_dir, temp_dir)
                if project_dir
                else {}
            )
        except InputPathRefused as refusal:
            return CompilationResult(
                success=False,
                exit_code=EXIT_INPUT_REFUSED,
                stdout="",
                stderr=str(refusal),
                output_pdf=None,
                log_file=None,
                color_mode=color_mode,
                temp_dir=temp_dir,
                message=str(refusal),
            )
        if expected_project_pictures is not None:
            digests = {}
            for filename, path in staged.items():
                with path.open("rb") as picture:
                    digests[filename] = _picture_digest(picture)
            if digests != expected_project_pictures:
                message = "A figure changed while preparing the preview. Preview the section again."
                return CompilationResult(
                    success=False,
                    exit_code=75,
                    stdout="",
                    stderr=message,
                    output_pdf=None,
                    log_file=None,
                    color_mode=color_mode,
                    temp_dir=temp_dir,
                    message=message,
                )
        if compile_places():
            from ._content_slots import compile_staged_in_slot

            return compile_staged_in_slot(
                temp_dir,
                project_dir,
                name=name,
                color_mode=color_mode,
                timeout=timeout,
                keep_aux=keep_aux,
                document=document,
                latex_program=latex_program,
                staged_pictures=staged,
                explicit_figures=tuple(figures or ()),
                preamble_dir=preamble_dir,
            )
        require_engine_allowed()
        confined_env = tex_env(temp_dir)

        # Step 1: Build complete LaTeX document
        is_complete = "\\documentclass" in latex_content
        build_cmd = [
            "python3",
            str(doc_builder),
            "--body-file",
            str(body_file),
            "--output",
            str(tex_file),
            "--color-mode",
            color_mode,
        ]
        if is_complete:
            build_cmd.append("--complete-document")
        else:
            preamble_dir = preamble_dir or project_dir
            for preamble in _stage_project_preamble(preamble_dir, temp_dir):
                build_cmd.extend(["--preamble-file", str(preamble)])
            if preamble_dir:
                build_cmd.extend(
                    [
                        "--project-root",
                        str(Path(preamble_dir).resolve()),
                        "--document",
                        document or DOCUMENT_DIRS[0],
                        "--stage-preview-inputs",
                    ]
                )

        build_result = subprocess.run(
            build_cmd,
            capture_output=True,
            text=True,
            # pdfTeX cuts a letter of several bytes in its messages.
            encoding="utf-8",
            errors="replace",
            timeout=30,
            cwd=str(temp_dir),
            env=confined_env,
        )
        if build_result.returncode != 0:
            return CompilationResult(
                success=False,
                exit_code=build_result.returncode,
                stdout=_truncate(build_result.stdout),
                stderr=_truncate(build_result.stderr),
                output_pdf=None,
                log_file=None,
                color_mode=color_mode,
                temp_dir=temp_dir,
                message=f"Document build failed: {_truncate(build_result.stderr, 200)}",
            )

        # Step 2: Compile to PDF
        compile_cmd = [
            "bash",
            str(compiler),
            "--tex-file",
            str(tex_file),
            "--output-dir",
            str(temp_dir),
            "--job-name",
            name,
            "--timeout",
            str(timeout),
            "--latex-program",
            latex_program,
        ]
        if keep_aux:
            compile_cmd.append("--keep-aux")
        compile_cmd.append("--quiet")

        compile_result = subprocess.run(
            compile_cmd,
            capture_output=True,
            text=True,
            # pdfTeX cuts a letter of several bytes in its messages.
            encoding="utf-8",
            errors="replace",
            timeout=timeout + 10,
            cwd=str(temp_dir),
            env=confined_env,
        )

        if says_turned_off(compile_result.stderr):
            return turned_off_result(color_mode=color_mode, temp_dir=temp_dir)

        # Determine final PDF path
        final_pdf: Optional[Path] = pdf_file if pdf_file.exists() else None
        if compile_result.returncode == 0 and project_dir and final_pdf:
            # In one step: a reader sees the earlier preview or this one.
            files = WorkspaceFiles(project_dir)
            preview = f".preview/{name}.pdf"
            files.write_bytes(preview, final_pdf.read_bytes(), files.workspace)
            final_pdf = files.workspace / preview

        # log_file: the on-disk log path if it exists, else None.
        log_file: Optional[Path] = log_path if log_path.exists() else None

        if compile_result.returncode == 0 and pdf_file.exists():
            return CompilationResult(
                success=True,
                exit_code=0,
                stdout=_truncate(compile_result.stdout),
                stderr=_truncate(compile_result.stderr),
                output_pdf=final_pdf,
                log_file=log_file,
                color_mode=color_mode,
                temp_dir=temp_dir,
                message=f"Content compiled successfully: {name}",
            )
        return CompilationResult(
            success=False,
            exit_code=compile_result.returncode,
            stdout=_truncate(compile_result.stdout),
            stderr=_truncate(compile_result.stderr),
            output_pdf=None,
            log_file=log_file,
            color_mode=color_mode,
            temp_dir=temp_dir,
            message=f"Compilation failed with exit code {compile_result.returncode}",
        )

    except subprocess.TimeoutExpired:
        # exit_code 124 is the POSIX `timeout(1)` convention; preserves
        # caller's ability to distinguish "took too long" from "latexmk
        # rejected the source" (which surfaces as 1 / 12 etc.).
        return CompilationResult(
            success=False,
            exit_code=124,
            stdout="",
            stderr=f"Content compilation timed out after {timeout} seconds",
            output_pdf=None,
            log_file=None,
            color_mode=color_mode,
            temp_dir=temp_dir,
            message=f"Content compilation timed out after {timeout} seconds",
        )
    except Exception as e:
        # exit_code -1 = our own internal error wrapper, never produced
        # by latexmk or `timeout`. Lets the Django view branch on
        # `exit_code == -1` to render "internal error, retry" rather
        # than the latexmk-flavoured failure UX.
        return CompilationResult(
            success=False,
            exit_code=-1,
            stdout="",
            stderr=str(e),
            output_pdf=None,
            log_file=None,
            color_mode=color_mode,
            temp_dir=temp_dir,
            message=str(e),
        )


def _truncate(text: str, limit: int = 2000) -> str:
    """Truncate text to limit. Used for stdout/stderr capture so the
    CompilationResult never carries multi-MB blobs through the Django
    JSON layer. The full latexmk log stays available via
    ``CompilationResult.log_file`` (path to the on-disk .log)."""
    return text[-limit:] if len(text) > limit else text


__all__ = [
    "DOCUMENT_DIRS",
    "compile_content",
    "preamble_source_files",
    "project_picture_digests",
    "project_pictures",
    "section_document",
]

# EOF
