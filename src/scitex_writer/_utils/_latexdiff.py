#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_latexdiff.py

r"""The ONE latexdiff backend, plus the diff-document signature block.

``process_diff.sh`` resolved ``latexdiff`` through a three-rung cascade (native
-> TeXLive module -> Apptainer container) in ``command_switching.src``. Only the
NATIVE rung is portable and verifiable; the other two silently produced either an
un-runnable command string or nothing at all, and the caller could not tell which.
This module keeps the native rung and FAILS LOUD with an install hint otherwise --
an empty or missing diff PDF is a wrong answer, not a degraded one.

The latexdiff invocation::

    latexdiff --encoding=utf8 --type=UNDERLINE --disable-citation-markup \
              --append-safecmd=cite,cite,citet,vclaim --append-textcmd=sclaim \
              OLD.tex NEW.tex > DIFF.tex

Claims are text here. latexdiff does not know ``\vclaim`` and ``\sclaim``, and for
an unknown command it shows the new version WITHOUT a mark and drops the old one:
every edit inside a registered sentence was invisible. ``\sclaim``'s last argument
is now compared as text and ``\vclaim`` may be marked. A number whose claim kept
its name but changed its value is the same command on both sides, so the old side
gets its old value written out first (:func:`_write_out_old_values`).

Three things that broke our diff documents are put right around that call.
latexdiff takes a ``\begin{document}`` inside a preamble comment for the real one
(:func:`_hide_commented_begin`), and it marks up the name inside
``\ifcsname ... \endcsname`` (:func:`_unmark_csnames`). And latexmk runs BibTeX
from the output directory, where a bibliography named ``./...`` is not looked up
on ``BIBINPUTS`` (:func:`_searchable_bibliography`).

:func:`add_signature` ports ``add_diff_signature.sh``: a metadata comment block
plus a ``fancyhdr`` page style, both inserted immediately before
``\begin{document}``. One hardening: the shell typeset a literal ``U+2192`` arrow
inside ``\fancyhead``; this emits ``$\rightarrow$``, which renders identically and
cannot blow up on a preamble whose Unicode setup differs from the compiled
manuscript's.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional

# latexdiff/perl noise that says nothing about the diff itself (the shell grepped
# these out of stderr, and so do we -- they are not failures).
_NOISE = ("gocryptfs not found", "Wide character in print")

BEGIN_DOCUMENT = "\\begin{document}"


class LatexdiffUnavailableError(RuntimeError):
    """Raised when ``latexdiff`` is not installed (fail loud, never no-op)."""


class LatexdiffFailedError(RuntimeError):
    """Raised when ``latexdiff`` ran but produced no usable diff document."""


def require_latexdiff() -> str:
    """Return the absolute path of ``latexdiff``, or raise with an install hint."""
    binary = shutil.which("latexdiff")
    if binary is None:
        raise LatexdiffUnavailableError(
            "latexdiff not found on PATH. It is REQUIRED to build the version-diff "
            "PDF -- there is no in-repo substitute, and emitting an unmarked PDF "
            "would misreport 'no changes'. Fix: install it (Debian/Ubuntu: "
            "`apt-get install latexdiff`; TeX Live: `tlmgr install latexdiff`), or "
            "skip the diff stage."
        )
    return binary


def _clean_stderr(text: str) -> str:
    """Drop the known-noise lines the shell filtered out of latexdiff's stderr."""
    lines = [
        line
        for line in (text or "").splitlines()
        if line.strip() and not any(noise in line for noise in _NOISE)
    ]
    return "\n".join(lines)


def _comment_start(line: str) -> int:
    """Index of the ``%`` that starts a comment in ``line``; its length if none."""
    match = re.search(r"(?<!\\)(?:\\\\)*%", line)
    return match.end() - 1 if match else len(line)


def _hide_commented_begin(tex: str) -> str:
    r"""Break up ``\begin{document}`` in comments before the real one.

    latexdiff splits preamble from body at the FIRST occurrence and does not look
    at comments. The rest of the preamble then lands in the body, where LaTeX
    refuses it ("Can be used only in preamble").
    """
    lines = tex.split("\n")
    for i, line in enumerate(lines):
        code = _comment_start(line)
        if BEGIN_DOCUMENT in line[:code]:
            break
        lines[i] = line[:code] + line[code:].replace(
            BEGIN_DOCUMENT, "\\begin {document}"
        )
    return "\n".join(lines)


def _claim_values(tex: str) -> dict:
    r"""``{claim id: {style: value}}`` from the definitions a compiled .tex carries.

    A definition reads ``\@namedef{v@claim@SAFE@STYLE}{... \else VALUE\fi}``
    (the first use also sets a link target), or just ``{VALUE}``.
    """
    safe_ids = dict(
        re.findall(r"^\\@namedef\{v@claim@id@([^{}]*)\}\{([^{}]*)\}", tex, re.M)
    )
    styles: dict = {}
    for safe, style, body in re.findall(
        r"^\\@namedef\{v@claim@([^@{}]*)@([^@{}]*)\}\{(.*)\}[ \t]*$", tex, re.M
    ):
        value = re.search(r"\\else (.*)\\fi$", body)
        styles.setdefault(safe, {})[style] = value.group(1) if value else body
    return {cid: styles[safe] for cid, safe in safe_ids.items() if safe in styles}


def _write_out_old_values(old: str, new: str) -> str:
    r"""Replace, in ``old``, each ``\vclaim`` whose value ``new`` changed or lost.

    The diff document carries the NEW definitions, so an old ``\vclaim`` would
    print the new number, or ``[claim:id]`` when the claim is gone.
    """
    before, after = _claim_values(old), _claim_values(new)

    def written_out(match: re.Match) -> str:
        style, cid = match.group(1) or "nature", match.group(2)
        value = before.get(cid, {}).get(style)
        if value is None or value == after.get(cid, {}).get(style):
            return match.group(0)
        return value

    return re.sub(r"\\vclaim(?:\[([^\]]*)\])?\{([^{}]*)\}", written_out, old)


def _unmark_csnames(diff: str) -> str:
    r"""Take ``\DIFadd``/``\DIFdel`` out of ``\ifcsname NAME\endcsname``.

    The name is read by TeX, never printed, and may not hold a command.
    """
    return re.sub(
        r"(\\(?:if)?csname\s*)\\DIF(?:add|del)(?:FL)?\{([^{}]*)\}(\s*\\endcsname)",
        r"\1\2\3",
        diff,
    )


#: Registered sentences print plainly in a diff. Their own underline around a
#: change mark is an underline in an underline: TeX cannot break such a line, and
#: long additions ran off the page.
_PLAIN_SENTENCES = (
    "\\ifdefined\\sclaim\\renewcommand{\\sclaim}[3]{#3}\\fi"
    " % the diff shows changes, not sentence marks\n"
)


#: Old and new value in one cell make a table taller than in the document. A
#: float cannot break, so the last rows fell off the page. ``\scitexdifffit``
#: prints the boxed table, scaled down when it is taller than most of the page
#: (the starred form scales height plus depth: a table hangs half below its line).
_FIT_TABLES = r"""\newsavebox{\scitexdiffbox}
\newcommand{\scitexdifffit}{%
  \ifdim\dimexpr\ht\scitexdiffbox+\dp\scitexdiffbox\relax>0.7\textheight
    \resizebox*{!}{0.7\textheight}{\usebox{\scitexdiffbox}}%
  \else\usebox{\scitexdiffbox}\fi}
"""


def _outer_tables(body: str) -> list:
    r"""``(start, end)`` of every outermost ``tabular``/``tabularx`` in ``body``.

    Pairs begins with ends by depth: latexdiff writes marks in front of either,
    so neither has to start a line, and a cell may hold a table of its own.
    """
    spans, depth, start = [], 0, 0
    for token in re.finditer(r"\\(begin|end)\{tabularx?\}", body):
        line = body[body.rfind("\n", 0, token.start()) + 1 : token.start()]
        if _comment_start(line) < len(line):
            continue
        if token.group(1) == "begin":
            if depth == 0:
                start = token.start()
            depth += 1
        elif depth:
            depth -= 1
            if depth == 0:
                spans.append((start, token.end()))
    return spans


def _fit_tables(diff: str) -> str:
    r"""Box every ``tabular``/``tabularx`` of the body so that it fits a page.

    Needs ``\resizebox``; a document without graphicx is left alone.
    """
    head, begin, body = diff.partition(BEGIN_DOCUMENT)
    if not re.search(r"^[^%\n]*\{graphicx\}", head, re.M):
        return diff
    spans = _outer_tables(body)
    if not spans:
        return diff
    for start, end in reversed(spans):
        body = (
            body[:start]
            + "\\begin{lrbox}{\\scitexdiffbox}%\n"
            + body[start:end]
            + "%\n\\end{lrbox}\\scitexdifffit"
            + body[end:]
        )
    return head + _FIT_TABLES + begin + body


def _searchable_bibliography(diff: str) -> str:
    r"""Drop the leading ``./`` of every file named in ``\bibliography{...}``.

    kpathsea reads a name starting with ``./`` as relative to the directory
    BibTeX runs in and skips ``BIBINPUTS``, so every citation became undefined.
    """

    def plain(match: re.Match) -> str:
        names = [n.strip() for n in match.group(2).split(",")]
        return match.group(1) + ",".join(n.removeprefix("./") for n in names) + "}"

    return re.sub(r"(\\bibliography\{)([^{}]*)\}", plain, diff)


def run_latexdiff(
    old_tex: Path,
    new_tex: Path,
    out_tex: Path,
    old_label: Optional[str] = None,
    new_label: Optional[str] = None,
) -> Path:
    """Write the latexdiff of ``old_tex`` -> ``new_tex`` to ``out_tex``.

    ``old_label`` / ``new_label`` name the two sides in the ``%DIF DEL`` /
    ``%DIF ADD`` header (latexdiff ``--label``) instead of their file paths. The
    old side is usually a temp file, and the diff is usually tracked: its path
    (``/tmp/tmpXXXX.tex``, ``/home/<user>/.cache/...``) would name the build
    host and change on every run. Without labels the given paths are named.

    Raises :class:`LatexdiffUnavailableError` when the binary is missing, and
    :class:`LatexdiffFailedError` when it fails or yields an empty document (the
    shell warned and carried on -- leaving a stale PDF to be mistaken for fresh).
    """
    binary = require_latexdiff()
    if old_label is None or new_label is None:
        old_label, new_label = str(old_tex), str(new_tex)
    with tempfile.TemporaryDirectory() as tmp:
        sides = []
        new_text = new_tex.read_text(encoding="utf-8")
        old_text = _write_out_old_values(old_tex.read_text(encoding="utf-8"), new_text)
        for name, text in (("old.tex", old_text), ("new.tex", new_text)):
            side = Path(tmp) / name
            side.write_text(_hide_commented_begin(text), encoding="utf-8")
            sides.append(str(side))
        proc = subprocess.run(
            [
                binary,
                "--encoding=utf8",
                "--type=UNDERLINE",
                "--disable-citation-markup",
                "--append-safecmd=cite,cite,citet,vclaim",
                "--append-textcmd=sclaim",
                f"--label={old_label}",
                f"--label={new_label}",
                *sides,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    stderr = _clean_stderr(proc.stderr)
    if proc.returncode != 0:
        raise LatexdiffFailedError(
            f"latexdiff exited {proc.returncode} comparing {old_tex} -> {new_tex}"
            + (f": {stderr}" if stderr else "")
        )
    if not proc.stdout.strip():
        raise LatexdiffFailedError(
            f"latexdiff produced an EMPTY document for {old_tex} -> {new_tex}"
            + (f": {stderr}" if stderr else "")
            + ". The inputs are probably not standalone LaTeX documents."
        )
    out_tex.parent.mkdir(parents=True, exist_ok=True)
    diff = _searchable_bibliography(_unmark_csnames(proc.stdout))
    if "\\sclaim" in diff:
        diff = diff.replace(BEGIN_DOCUMENT, _PLAIN_SENTENCES + BEGIN_DOCUMENT, 1)
    diff = _fit_tables(diff)
    out_tex.write_text(diff, encoding="utf-8")
    return out_tex


def _signature_comment(
    old_version: str,
    new_version: str,
    doc_type: str,
    author: str,
    email: str,
    commit: str,
    branch: str,
    stamp: str,
) -> str:
    """The ``%%``-comment metadata block (never typeset; the arrow is safe here)."""
    rule = "%% " + "=" * 77
    return "\n".join(
        [
            "",
            rule,
            "%% Diff Document Metadata (Auto-generated)",
            rule,
            f"%% Comparison: v{old_version} → v{new_version}",
            f"%% Generated: {stamp}",
            f"%% User: {author} <{email}>",
            f"%% Document: {doc_type}",
            f"%% Git commit: {commit}",
            f"%% Git branch: {branch}",
            rule,
            "",
        ]
    )


def _signature_preamble(
    old_version: str, new_version: str, doc_type: str, author: str, stamp: str
) -> str:
    """The ``fancyhdr`` page style stamped onto every page of the diff PDF."""
    return "\n".join(
        [
            "\\usepackage{fancyhdr}",
            "\\usepackage{lastpage}",
            "",
            "\\fancypagestyle{diffstyle}{",
            "    \\fancyhf{}",
            "    \\renewcommand{\\headrulewidth}{0.4pt}",
            "    \\renewcommand{\\footrulewidth}{0.4pt}",
            "    \\fancyhead[L]{\\small\\textit{Diff: v"
            f"{old_version}" + " $\\rightarrow$ v" + f"{new_version}" + "}}",
            f"    \\fancyhead[R]{{\\small\\textit{{{doc_type}}}}}",
            f"    \\fancyfoot[L]{{\\small Generated: {stamp}}}",
            "    \\fancyfoot[C]{\\small Page \\thepage\\ of \\pageref{LastPage}}",
            f"    \\fancyfoot[R]{{\\small {author}}}",
            "}",
            "",
            "\\AtBeginDocument{\\pagestyle{diffstyle}}",
            "",
        ]
    )


def add_signature(
    diff_tex: Path,
    old_version: str,
    new_version: str,
    doc_type: str = "manuscript",
    author: str = "unknown",
    email: str = "unknown",
    commit: str = "unknown",
    branch: str = "unknown",
    now: Optional[datetime] = None,
) -> Path:
    """Stamp the metadata comment + ``fancyhdr`` style into ``diff_tex`` in place.

    Both blocks land immediately before the FIRST ``\\begin{document}``. A diff
    document with no ``\\begin{document}`` is not a compilable document, so this
    raises instead of writing an unusable file (the shell silently skipped the
    preamble half and left the comment half behind).
    """
    text = diff_tex.read_text(encoding="utf-8")
    if BEGIN_DOCUMENT not in text:
        raise LatexdiffFailedError(
            f"{diff_tex} carries no {BEGIN_DOCUMENT} -- it is not a standalone "
            "LaTeX document and cannot be compiled into a diff PDF."
        )
    stamp = (now or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    comment = _signature_comment(
        old_version, new_version, doc_type, author, email, commit, branch, stamp
    )
    preamble = _signature_preamble(
        old_version, new_version, doc_type, author, stamp[:16]
    )
    head, sep, tail = text.partition(BEGIN_DOCUMENT)
    diff_tex.write_text(
        head + comment + preamble + sep + tail,
        encoding="utf-8",
    )
    return diff_tex


__all__ = [
    "BEGIN_DOCUMENT",
    "LatexdiffFailedError",
    "LatexdiffUnavailableError",
    "add_signature",
    "require_latexdiff",
    "run_latexdiff",
]

# EOF
