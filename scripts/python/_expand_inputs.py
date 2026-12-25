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
from pathlib import Path
from typing import Optional, Set, Tuple

from _confine_rule import load as _load_confine_rule
from _input_sites import brace_depth, collapse_guarded_inputs, in_comment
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


def _style_fallback(input_path: Path) -> Optional[Path]:
    r"""Resolve a latex_styles \input against 00_shared/latex_styles by basename.

    Preamble styles are \input via contents/latex_styles/ -- a dev-only,
    UNCOMMITTED symlink to 00_shared/latex_styles that a fresh clone/CI/worktree
    lacks. Resolved from cwd (= project root), like ./-prefixed inputs. Returns
    None if not a style input or the fallback is absent.
    """
    if "latex_styles" in input_path.parts:
        candidate = Path("00_shared") / "latex_styles" / input_path.name
        if candidate.exists():
            return candidate
    return None


def _in_project_folder(input_file: str) -> Optional[Path]:
    """``input_file`` in the main folder of ``<project>/.scitex/writer``."""
    workspace = Path.cwd()
    written = Path(input_file)
    if workspace.parts[-2:] != (".scitex", "writer") or written.is_absolute():
        return None
    candidate = workspace.parents[1] / written
    return candidate if candidate.is_file() else None


def _resolve_input(input_file: str, file_path: Path) -> Tuple[str, Path]:
    r"""``(name with .tex, path)`` for an ``\input{input_file}`` in ``file_path``.

    ``./``-prefixed paths are relative to the compile directory (the project
    root); others to the including file's directory. A missing latex_styles
    path falls back to 00_shared/latex_styles (see _style_fallback). A path
    that is in neither place is looked up from the project's main folder.
    """
    if not input_file.endswith(".tex"):
        input_file += ".tex"
    input_path = Path(input_file)
    if not input_path.is_absolute() and not input_file.startswith("./"):
        input_path = file_path.parent / input_path
    if not input_path.exists():
        fb = _style_fallback(input_path)
        if fb is None:
            fb = _in_project_folder(input_file)
        if fb is not None:
            input_path = fb
    return input_file, input_path


def _runtime_input(line: str, match: "re.Match", file_path: Path, root: Path) -> str:
    r"""``line`` with its ``\input`` kept, its path made compile-dir relative.

    Used for an ``\input`` inside an open brace group, which the flattener
    must not inline (see _input_sites). LaTeX resolves the path from the
    compile directory, so it is rewritten to the file the flattener would have
    inlined. A file that does not exist is left as written: LaTeX reports it.
    """
    _, input_path = _resolve_input(match.group(1), file_path)
    if not input_path.exists() or _outside_project(input_path, root):
        return line
    target = Path(os.path.relpath(input_path.absolute(), Path.cwd())).as_posix()
    return line[: match.start(1)] + target + line[match.end(1) :]


def expand_inputs(
    file_path: Path,
    processed: Set[Path] = None,
    depth: int = 0,
    max_depth: int = 10,
    errors: Optional[list] = None,
    root: Optional[Path] = None,
) -> str:
    r"""
    Recursively expand \input{} commands.

    Args:
        file_path: TeX file to process
        processed: Set of already processed files (prevents infinite loops)
        depth: Current recursion depth
        max_depth: Maximum recursion depth
        errors: Accumulator for FATAL preamble-style misses (fail-loud). The
            top-level caller passes a list and aborts the compile if it is
            non-empty after expansion.
        root: Directory nothing outside of which is read (default: the
            confinement root of the top-level file's workspace).

    Returns:
        Expanded content as string
    """
    if processed is None:
        processed = set()
    if errors is None:
        errors = []
    if root is None:
        root = _project_root(file_path)

    if depth > max_depth:
        return f"% ERROR: Max recursion depth ({max_depth}) exceeded\n"

    if not file_path.exists():
        return f"% SKIPPED: \\input{{{_shown(file_path)}}} (file not found)\n"

    if _outside_project(file_path, root):
        msg = f"input is outside the project and was not read: {_shown(file_path)}"
        errors.append(msg)
        return f"% FATAL: {msg}\n"

    # Prevent infinite loops
    file_path = file_path.resolve()
    if file_path in processed:
        return (
            f"% SKIPPED: \\input{{{_shown(file_path)}}} "
            "(already processed - circular reference)\n"
        )

    processed.add(file_path)

    # Read file
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        return f"% ERROR: Could not read {_shown(file_path)}: {e}\n"

    # A writer-managed style file (its macros print claim values) is compiled
    # as the installed writer ships it, never from a stale project copy.
    content = managed_content(file_path, content)

    # A legacy \IfFileExists{F}{\input{F}}{} guard (old vendored packages.tex)
    # is a plain \input: inlining F inside that argument broke its catcodes.
    content = collapse_guarded_inputs(content)

    # Find all \input{} commands (but not commented lines)
    lines = deque(content.split("\n"))
    result_lines = []
    braces = 0  # brace depth of this file's text before the current line

    while lines:
        line = lines.popleft()
        # Skip commented lines
        if re.match(r"^\s*%", line):
            result_lines.append(line)
            continue

        # Check for \input{} command
        match = re.search(r"\\input\{([^}]+)\}", line)
        if match and in_comment(line, match.start()):
            match = None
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
            result_lines.append(_runtime_input(line, match, file_path, root))
            continue

        if match:
            input_file, input_path = _resolve_input(match.group(1), file_path)

            # Add header comment. An empty line is a new paragraph: none where
            # the file stands in a sentence ("was \input{acc} percent").
            if not beside:
                result_lines.append("")
            result_lines.append("% " + "=" * 70)
            result_lines.append(f"% File: {_shown(input_file)}")
            result_lines.append("% " + "=" * 70)

            if input_path.exists():
                expanded = expand_inputs(
                    input_path,
                    processed=processed,
                    depth=depth + 1,
                    max_depth=max_depth,
                    errors=errors,
                    root=root,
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
                errors.append(msg)
                result_lines.append(f"% FATAL: {msg}")
            else:
                result_lines.append(
                    f"% SKIPPED: \\input{{{input_file}}} (file not found)"
                )
            if not beside:
                result_lines.append("")
            elif rest.strip():
                lines.appendleft(rest)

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
