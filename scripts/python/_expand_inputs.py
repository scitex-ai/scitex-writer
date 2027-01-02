#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_expand_inputs.py
# Purpose: Recursive \input expansion for compile_tex_structure.py (moved
#          from there; compile_tex_structure re-exports it).

r"""Recursive ``\input`` expansion: the flattener's inlining step."""

import os
import re
from collections import deque
from functools import partial
from pathlib import Path
from typing import Optional, Set, Tuple

from _confine_rule import load as _load_confine_rule
from _input_sites import (
    brace_depth,
    collapse_guarded_inputs,
    in_comment,
    left_to_latex,
)
from _managed_styles import managed_content
from _shown_path import shown_path as _shown

_rule = _load_confine_rule()
confinement_root = _rule.confinement_root
links_refused = _rule.links_refused
outside_target = _rule.outside_target


def _project_root(top_file: Path) -> Path:
    """The confinement root of the document ``top_file`` (``<ws>/<doc>/x.tex``)."""
    return confinement_root(top_file.resolve().parent.parent)


def _outside_project(path: Path, root: Path) -> bool:
    """True when reading ``path`` would read something outside ``root``.

    The flattener opens files itself, so the TeX-level file-access settings do
    not cover it; it applies the same rule (scitex_writer._compile._confine).
    """
    return outside_target(path, root, follow=links_refused()) is not None


def _is_style_input(input_file: str) -> bool:
    r"""True if an \input target is a preamble style file (latex_styles/)."""
    return "latex_styles" in Path(input_file).parts


#: Written by a compile when there is something to write (template packages.tex).
_GENERATED = (
    "claims_rendered.tex",
    "clew_presentation_toggles.tex",
    "clew_rendered.tex",
    "sclaims_rendered.tex",
    "scitex_writer_version.tex",
)
#: The places of the template's 03_revision/base.tex for comments and answers.
_REVISION_SLOT = re.compile(
    r"03_revision/contents/(?:editor/E|reviewer(\d+)/R\1)"
    r"_\d\d_(?:comments|response|revision)\.tex\Z"
)
#: Files of the TeX distribution that are read with \input.
_OF_TEX = ("binhex", "epsf", "glyphtounicode", "glyphtounicode-cmr", "insbox", "xy")


def _may_be_absent(input_file: str, file_path: Path) -> bool:
    r"""True for what a compile generates and for an unused place of a revision.

    ``compiled/FINAL.tex`` holds the figures or tables; without any there is
    none. It is generated itself, and so are the files it names. No other
    ``\input`` may be missing.
    """
    path = Path(input_file)
    final = ("compiled", "FINAL.tex")
    return (
        path.name in _GENERATED
        or path.parts[-2:] == final
        or (file_path.parts[-2:] == final and path.parts[-2:-1] == ("compiled",))
        or _REVISION_SLOT.search(path.as_posix()) is not None
    )


def _fatal(message: str, errors: list) -> str:
    """Note that text would be missing; returns the comment that says so."""
    errors.append(message)
    return f"% FATAL: {message}\n"


def _consider(path, present, observe):
    if observe is not None:
        observed = observe(Path(os.path.abspath(path)), present)
        if observed is not None:
            return observed
    return present


def _style_fallback(
    input_path: Path, consider=None, *, compile_dir=Path(".")
) -> Optional[Path]:
    r"""Resolve a latex_styles \input against 00_shared/latex_styles by basename.

    Preamble styles are \input via contents/latex_styles/ -- a dev-only,
    UNCOMMITTED symlink to 00_shared/latex_styles that a fresh clone/CI/worktree
    lacks. Resolved from cwd (= project root), like ./-prefixed inputs. Returns
    None if not a style input or the fallback is absent.
    """
    if "latex_styles" in input_path.parts:
        candidate = compile_dir / "00_shared" / "latex_styles" / input_path.name
        if _consider(candidate, candidate.exists(), consider):
            return candidate
    return None


def _in_project_folder(
    input_file: str, workspace: Path, consider=None
) -> Optional[Path]:
    """``input_file`` in the main folder of ``<project>/.scitex/writer``."""
    if getattr(consider, "allow_project_fallback", True) is False:
        return None
    written = Path(input_file)
    if workspace.parts[-2:] != (".scitex", "writer") or written.is_absolute():
        return None
    candidate = workspace.parents[1] / written
    return candidate if _consider(candidate, candidate.is_file(), consider) else None


def _resolve_input(
    input_file: str, file_path: Path, consider=None, *, compile_dir=None
) -> Tuple[str, Path]:
    r"""``(name with .tex, path)`` for an ``\input{input_file}`` in ``file_path``.

    ``./``-prefixed paths are relative to the compile directory (the project
    root); others to the including file's directory. A missing latex_styles
    path falls back to 00_shared/latex_styles (see _style_fallback). A path
    that is in neither place is looked up from the project's main folder.
    """
    if not input_file.endswith(".tex"):
        input_file += ".tex"
    input_path = Path(input_file)
    if not input_path.is_absolute():
        parent = (
            (compile_dir or Path("."))
            if input_file.startswith("./")
            else file_path.parent
        )
        input_path = parent / input_path
    if not _consider(input_path, input_path.exists(), consider):
        fb = _style_fallback(input_path, consider, compile_dir=compile_dir or Path("."))
        if fb is None:
            fb = _in_project_folder(input_file, compile_dir or Path.cwd(), consider)
        if fb is not None:
            input_path = fb
    return input_file, input_path


def _runtime_input(
    line: str,
    match: "re.Match",
    file_path: Path,
    root: Path,
    consider=None,
    *,
    compile_dir=None,
) -> str:
    r"""``line`` with its ``\input`` kept, its path made compile-dir relative.

    Used for an ``\input`` inside an open brace group, which the flattener
    must not inline (see _input_sites). LaTeX resolves the path from the
    compile directory, so it is rewritten to the file the flattener would have
    inlined. A file that does not exist is left as written: LaTeX reports it.
    """
    _, input_path = _resolve_input(
        match.group(1), file_path, consider, compile_dir=compile_dir
    )
    if not _consider(input_path, input_path.exists(), consider) or _outside_project(
        input_path, root
    ):
        return line
    target = Path(os.path.relpath(input_path, compile_dir or Path.cwd())).as_posix()
    return line[: match.start(1)] + target + line[match.end(1) :]


def expand_inputs(
    file_path: Path,
    processed: Set[Path] = None,
    depth: int = 0,
    max_depth: int = 10,
    errors: Optional[list] = None,
    root: Optional[Path] = None,
    once: Optional[Set[Path]] = None,
    consider=None,
    read_text=None,
    *,
    compile_dir: Optional[Path] = None,
) -> str:
    r"""
    Recursively expand \input{} commands.

    Args:
        file_path: TeX file to process
        processed: The files being read right now, from the top file down to
            the one with this ``\input``: reading one of them again would never
            end. A file that was read to its end may be read again, as in LaTeX.
        depth: Current recursion depth
        max_depth: Maximum recursion depth
        errors: Accumulator for text that would be missing in the PDF: a file
            that is not there, cannot be read, or inputs itself. The top-level
            caller passes a list and aborts the compile if it is non-empty
            after expansion.
        root: Directory nothing outside of which is read (default: the
            confinement root of the top-level file's workspace).
        once: Style files read so far; each is read once.
        compile_dir: Base directory for project-relative paths. Defaults to cwd.

    Returns:
        Expanded content as string
    """
    show = partial(_shown, compile_dir=compile_dir)
    if processed is None:
        processed = set()
    if errors is None:
        errors = []
    if root is None:
        root = _project_root(file_path)

    if depth > max_depth:
        msg = f"Max recursion depth ({max_depth}) exceeded at {show(file_path)}"
        return _fatal(msg, errors)

    if not _consider(file_path, file_path.exists(), consider):
        return _fatal(f"file not found: {show(file_path)}", errors)

    if _outside_project(file_path, root):
        msg = f"input is outside the project and was not read: {show(file_path)}"
        return _fatal(msg, errors)

    # Prevent infinite loops
    file_path = file_path.resolve()
    if file_path in processed:
        msg = f"circular reference: {show(file_path)} inputs itself without end"
        return _fatal(msg, errors)
    if once is None:
        once = set()
    if _is_style_input(file_path.as_posix()):
        # Definitions, not text: a second \newcommand of one name is an error.
        if file_path in once:
            return f"% \\input{{{show(file_path)}}}: this style file was read above\n"
        once.add(file_path)

    processed = processed | {file_path}

    # Read file
    try:
        if read_text is None:
            content = file_path.read_text(encoding="utf-8")
        else:
            content = read_text(file_path)
    except Exception as e:
        msg = f"cannot read {show(file_path)} (is it saved as UTF-8?): {e}"
        return _fatal(msg, errors)

    # A writer-managed style file (its macros print claim values) is compiled
    # as the installed writer ships it, never from a stale project copy.
    content = managed_content(file_path, content)

    # A legacy \IfFileExists{F}{\input{F}}{} guard (old vendored packages.tex)
    # is a plain \input: inlining F inside that argument broke its catcodes.
    content = collapse_guarded_inputs(content)

    # Find all \input{} commands (but not commented lines)
    lines = deque(content.split("\n"))
    result_lines = []
    above = []  # this file's lines so far, as they are written
    braces = 0  # brace depth of this file's text before the current line

    while lines:
        line = lines.popleft()
        # Skip commented lines
        if re.match(r"^\s*%", line):
            result_lines.append(line)
            continue

        above.append(line)
        # Check for \input{} command
        match = re.search(r"\\input\{([^}]+)\}", line)
        if match and in_comment(line, match.start()):
            match = None
        if (
            match
            and not _resolve_input(
                match.group(1), file_path, consider, compile_dir=compile_dir
            )[1].exists()
        ):
            before = "\n".join([*above[:-1], line[: match.start()]])
            name = match.group(1).removesuffix(".tex")
            if name in _OF_TEX or left_to_latex(before):
                match = None  # stays as written; LaTeX finds, skips or reports it
        site_depth = brace_depth(line[: match.start()], braces) if match else 0
        beside = False  # is there text beside the \input on its line?
        if match and site_depth == 0:
            # Keep what stands around the \input on its line: a guard such as
            # \ifcsname ... \else\input{F}\fi was dropped, and with it the
            # choice it makes. The rest may hold another \input, so it is
            # looked at as a line of its own.
            before, rest = line[: match.start()], line[match.end() :]
            beside = bool(before.strip() or rest.strip())
            if before.strip():
                # "%": the line end that is new here must not become a space
                result_lines.append(before + "%")
            braces = 0
        else:
            braces = brace_depth(line, braces)

        if match and site_depth > 0:
            # Inside an open group (a macro argument): inlining would tokenize
            # the file before its own catcode changes run. Keep the \input.
            result_lines.append(
                _runtime_input(
                    line, match, file_path, root, consider, compile_dir=compile_dir
                )
            )
            continue

        if match:
            input_file, input_path = _resolve_input(
                match.group(1), file_path, consider, compile_dir=compile_dir
            )

            # Add header comment. An empty line is a new paragraph: none where
            # the file stands in a sentence ("was \input{acc} percent").
            if not beside:
                result_lines.append("")
            result_lines.append("% " + "=" * 70)
            result_lines.append(f"% File: {show(input_file)}")
            result_lines.append("% " + "=" * 70)

            if _consider(input_path, input_path.exists(), consider):
                expanded = expand_inputs(
                    input_path,
                    processed=processed,
                    depth=depth + 1,
                    max_depth=max_depth,
                    errors=errors,
                    root=root,
                    once=once,
                    consider=consider,
                    read_text=read_text,
                    compile_dir=compile_dir,
                )
                # Beside other text, the end of the file is one line end, as in
                # TeX: a space, and not a new paragraph.
                if beside:
                    expanded = expanded.removesuffix("\n")
                    last = expanded.rsplit("\n", 1)[-1]
                    if in_comment(last, len(last)) and not rest[:1].strip():
                        # The file ends in "%", so the space comes from this
                        # line; at a line start TeX would skip it without "{}".
                        rest = "{}" + rest
                result_lines.append(expanded)
            elif _is_style_input(input_file):
                # FAIL LOUD: a missing PREAMBLE STYLE input silently yields a
                # broken PDF (undefined \linenumbers etc.) on exit 0.
                msg = (
                    f"preamble style input not found: \\input{{{input_file}}} "
                    f"(searched contents/ and 00_shared/latex_styles/)"
                )
                result_lines.append(_fatal(msg, errors).rstrip("\n"))
            else:
                note = f"% SKIPPED: \\input{{{input_file}}} (file not found)"
                if not _may_be_absent(input_file, file_path):
                    msg = f"\\input{{{match.group(1)}}} in {show(file_path)}"
                    note = _fatal(f"file not found: {msg}", errors).rstrip("\n")
                result_lines.append(note)
            if not beside:
                result_lines.append("")
            elif rest.strip():
                lines.appendleft(rest)
                above[-1] = line[: match.end()]

        else:
            # No \input command, keep line as-is
            result_lines.append(line)

    return "\n".join(result_lines)


def runtime_text(content: str, top_file: Path) -> str:
    r"""The text of the project's files the expanded ``content`` still inputs.

    An ``\input`` inside a macro argument is not inlined (:func:`_runtime_input`),
    so what such a file cites or marks is not in ``content`` itself.
    """
    root = _project_root(top_file)
    texts = []
    for line in content.split("\n"):
        for match in re.finditer(r"\\input\{([^}#\\]+)\}", line):
            if in_comment(line, match.start()):
                continue
            _, path = _resolve_input(match.group(1), top_file)
            if path.is_file() and not _outside_project(path, root):
                texts.append(path.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(texts)


__all__ = ["expand_inputs", "runtime_text", "_is_style_input", "_style_fallback"]

# EOF
