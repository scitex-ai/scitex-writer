#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_input_sites.py
# Purpose: Decide where the flattener may inline an \input (helpers for
#          compile_tex_structure.py, kept apart for its line limit).

r"""Where an ``\input`` may be inlined, and how a legacy guard is undone.

TeX assigns catcodes when it TOKENIZES text. ``\input`` at run time reads a
file at the moment it executes, so a ``\makeatletter`` on the file's first line
governs the rest of it. Inlining the same text INSIDE a brace group that is a
macro argument changes that: the whole argument is tokenized before any of it
runs, so ``\makeatletter`` acts too late and ``#`` lands in whatever definition
the macro stores its argument in. A generated file such as
``00_shared/claims_rendered.tex`` then defines ``\vclaim`` with ``@`` read as
"other" (every use fails with "Use of \v doesn't match its definition") and
the log opens with "Illegal parameter number in definition of ...".

Projects created before 2026-08-18 carry exactly that shape in their vendored
``packages.tex``::

    \IfFileExists{../../00_shared/claims_rendered.tex}{%
      \input{../../00_shared/claims_rendered.tex}%
    }{}

Two rules, both general:

1. ``collapse_guarded_inputs``: an ``\IfFileExists{F}{\input{F}}{}`` guard
   whose only body is the ``\input`` of the same file becomes a plain
   ``\input{F}``. Existence is already the flattener's job (it inlines the file
   or emits a "SKIPPED" comment for the files a compile generates), so the
   guard adds nothing and the result is what the current template ships. Old projects compile without edits.
2. ``brace_depth`` lets the flattener see an ``\input`` sitting inside an open
   group of any other kind. It must not inline there; it keeps the ``\input``
   (TeX's own semantics) with the path rewritten to resolve from the compile
   directory, as the flattener resolved it.
"""

import re

#: ``\IfFileExists{F}{<ws/%>\input{F}<ws/%>}{}`` with the same F twice.
_GUARDED_INPUT_RE = re.compile(
    r"\\IfFileExists\{(?P<f>[^{}\n]+)\}\{%?[ \t]*\n?[ \t]*"
    r"\\input\{(?P=f)\}%?[ \t]*\n?[ \t]*\}\{\}"
)

#: An unescaped ``%`` (a ``\%`` is a literal percent sign, not a comment).
_COMMENT_RE = re.compile(r"(?<!\\)%.*")
#: An unescaped brace.
_BRACE_RE = re.compile(r"(?<!\\)[{}]")


def collapse_guarded_inputs(content: str) -> str:
    r"""Replace each ``\IfFileExists{F}{\input{F}}{}`` guard by ``\input{F}``."""
    return _GUARDED_INPUT_RE.sub(lambda m: "\\input{" + m.group("f") + "}", content)


def brace_depth(text: str, depth: int = 0) -> int:
    r"""``depth`` after ``text``: +1 per unescaped ``{``, -1 per ``}``.

    Comments are ignored. Never below zero, so a stray ``}`` cannot make a
    later top-level ``\input`` look nested.
    """
    for brace in _BRACE_RE.findall(_COMMENT_RE.sub("", text)):
        depth = depth + 1 if brace == "{" else max(depth - 1, 0)
    return depth


def in_comment(line: str, position: int) -> bool:
    r"""Is ``position`` behind an unescaped ``%``, so that TeX never sees it?"""
    comment = _COMMENT_RE.search(line)
    return comment is not None and comment.start() < position



#: What decides whether TeX reads on: \if... \else \fi, not \ifthenelse or \iff.
_SWITCH_RE = re.compile(
    r"\\(?P<if>if(?!f(?![a-zA-Z@])|thenelse(?![a-zA-Z@]))[a-zA-Z@]*)"
    r"|\\(?P<fi>fi)(?![a-zA-Z@])|\\(?P<begin>begin|end)\{(?P<env>comment|verbatim\*?"
    r"|lstlisting|filecontents\*?)\}|\\end\{(?P<doc>document)\}"
)


def left_to_latex(before: str) -> bool:
    r"""May TeX never reach what follows ``before``?

    True inside ``\if...`` and ``comment`` or ``verbatim`` text and behind
    ``\end{document}``. Which branch is read is LaTeX's to decide, so a missing
    file there is LaTeX's to report.
    """
    depth, unread = 0, 0
    for found in _SWITCH_RE.finditer(_COMMENT_RE.sub("", before)):
        if found["doc"]:
            return True
        if found["env"]:
            unread += 1 if found["begin"] == "begin" else -1
        elif not unread:
            depth = max(depth + (1 if found["if"] else -1), 0)
    return depth > 0 or unread > 0


__all__ = ["brace_depth", "collapse_guarded_inputs", "in_comment", "left_to_latex"]

# EOF
