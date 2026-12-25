#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_tectonic_compat.py
# Purpose: Tectonic-engine compatibility transforms for the flattened TeX.
#          Extracted verbatim from compile_tex_structure.py to keep that module
#          under the line limit (same pattern as _tex_signature.py /
#          _build_id.py); pure helper, no behavior change.

import re
from pathlib import Path

from _printed_claims import _argument

_COUNT_LINE = re.compile(r"(?<![A-Za-z{\\])\\scitexcountline(?=\{[^{}#]+\})")


def _inline_count_line(content: str) -> str:
    r"""``\scitexcountline{file}{English}`` as the line that is printed."""
    while match := _COUNT_LINE.search(content):
        name, at = _argument(content, match.end())
        line, end = _argument(content, at)
        if line is None:
            break
        if Path(name).is_file():
            line = Path(name).read_text(encoding="utf-8")
        content = content[: match.start()] + line + content[end:]
    return content


def apply_tectonic_compat(expanded_content: str, base_tex: Path) -> str:
    r"""Rewrite the flattened TeX for tectonic compatibility.

    Disables packages/commands that tectonic chokes on (lineno, bashful,
    \linenumbers) and inlines \readwordcount{file} (and \readwordcountnoun)
    with the file's contents (tectonic has no shell-escape).
    Returns the transformed content.
    """
    # Comment out incompatible packages
    expanded_content = re.sub(
        r"(\\usepackage\{[^}]*lineno[^}]*\})",
        r"% \1  % Disabled for tectonic",
        expanded_content,
    )
    expanded_content = re.sub(
        r"(\\usepackage\{[^}]*bashful[^}]*\})",
        r"% \1  % Disabled for tectonic",
        expanded_content,
    )
    # Comment out \linenumbers command
    expanded_content = re.sub(
        r"(^\\linenumbers)",
        r"% \1  % Disabled for tectonic",
        expanded_content,
        flags=re.MULTILINE,
    )

    def _counted_in_characters(count_file):
        return Path(count_file).with_name("unit.txt").is_file()

    expanded_content = _inline_count_line(expanded_content)

    # Replace \readwordcount{file} with actual file contents
    def replace_wordcount(match):
        file_path = match.group(1)
        try:
            # Resolve file path (could be relative or absolute)
            if not file_path.startswith("/"):
                # Paths starting with ./ are relative to project root, not base_tex
                if file_path.startswith("./"):
                    # Use current working directory as base (should be project root)
                    full_path = Path(file_path)
                else:
                    # Relative to base_tex directory
                    full_path = base_tex.parent / file_path
            else:
                full_path = Path(file_path)

            # Read the count value
            with open(full_path, "r") as f:
                count_value = f.read().strip()

            # Match the \readwordcount macro's thousands separator (e.g.
            # 1,259) so tectonic mode (which inlines the raw number) renders
            # the same as the latexmk/pdflatex path.
            if count_value.isdigit():
                count_value = f"{int(count_value):,}"
            return count_value
        except Exception as e:
            # If file can't be read, return a placeholder with debug info
            return f"??({e})"

    # \readwordcountnoun{file}{singular}{plural}: the count, then its noun
    # (singular for exactly 1), as formatting.tex's macro prints it.
    def replace_wordcount_noun(match):
        count_text = replace_wordcount(match)
        noun = match.group(2) if count_text == "1" else match.group(3)
        if noun in ("word", "words") and _counted_in_characters(match.group(1)):
            noun = noun.replace("word", "character")
        return f"{count_text}~{noun}"

    expanded_content = re.sub(
        r"\\readwordcountnoun\{([^}]+)\}\{([^}]*)\}\{([^}]*)\}",
        replace_wordcount_noun,
        expanded_content,
    )
    expanded_content = re.sub(
        r"\\readwordcount\{([^}]+)\}", replace_wordcount, expanded_content
    )
    return expanded_content


__all__ = ["apply_tectonic_compat"]

# EOF
